from __future__ import annotations

import os
from datetime import date
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from krx_research.cloud_sync.credentials import DriveCredentials
from krx_research.cloud_sync.service import (
    CloudArchiveError,
    StockDriveSyncService,
    SyncContext,
    TransientSourceError,
)
from krx_research.cloud_sync.repository import menu5_complete


class CloudSyncServiceTests(unittest.TestCase):
    def test_old_date_recovery_preserves_newer_state_and_replays_until_snapshot_is_saved(self):
        old_day, state_day = date(2026, 10, 20), date(2026, 11, 6)
        for snapshot_fails in (False, True):
            with self.subTest(snapshot_fails=snapshot_fails), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                service = StockDriveSyncService(SyncContext(
                    root, DriveCredentials('id', 'secret', 'refresh', 'folder', 'key')))
                metadata = {'state': {'reference_date': state_day.isoformat()},
                            'completed_stage': 'menu7', 'delta_folder_id': 'deltas'}
                archive = SimpleNamespace(path=root/'delta.tar.gz', manifest={})
                drive = MagicMock(root_folder_id='root')
                with patch('krx_research.cloud_sync.service.open_cloud_connection'), patch(
                    'krx_research.cloud_sync.service.DatabaseArchiveService') as archives, patch(
                    'krx_research.cloud_sync.service.ArchiveCipher.encrypt'), patch.object(
                    service, '_delta_record', return_value={'reference_date': old_day.isoformat()}
                ), patch.object(service, '_executable'), patch.object(
                    service, '_state_record', return_value={'reference_date': state_day.isoformat()}
                ):
                    exporter = archives.return_value
                    exporter.export_delta.return_value = archive
                    exporter.export_snapshot.return_value = archive
                    if snapshot_fails:
                        exporter.export_snapshot.side_effect = RuntimeError('interrupted snapshot')
                        with self.assertRaisesRegex(RuntimeError, 'interrupted snapshot'):
                            service._publish_checkpoint(drive, metadata, root, 'db', old_day, 'commit', 'menu5')
                        self.assertEqual([old_day.isoformat()], metadata['replay_delta_dates'])
                    else:
                        service._publish_checkpoint(drive, metadata, root, 'db', old_day, 'commit', 'menu5')
                        self.assertNotIn('replay_delta_dates', metadata)
                    self.assertEqual(state_day, exporter.export_snapshot.call_args.kwargs['reference_date'])
                    self.assertEqual(state_day.isoformat(), metadata['state']['reference_date'])
                    self.assertEqual('menu7', metadata['completed_stage'])
                    self.assertEqual('menu5', metadata['stage_dates'][old_day.isoformat()])

    def test_weekend_is_skipped_before_database_or_drive_access(self) -> None:
        context = MagicMock()
        service = StockDriveSyncService(context)
        for day in (date(2026, 11, 14), date(2026, 11, 15)):
            for stage in ('menu5', 'menu7'):
                with self.subTest(day=day, stage=stage), patch(
                    'krx_research.cloud_sync.service.database_conninfo') as database:
                    result = service.cloud_run(day, stage=stage)
                    self.assertEqual('non-trading-day', result['status'])
                    self.assertEqual([], result['checkpoints'])
                    database.assert_not_called()
                    context.drive.assert_not_called()

    def test_child_script_receives_project_src_on_pythonpath(self) -> None:
        root = Path.cwd()
        credentials = DriveCredentials("id", "secret", "refresh", "folder", "key")
        service = StockDriveSyncService(SyncContext(root, credentials))

        with patch.dict(os.environ, {"PYTHONPATH": "existing-path"}), patch(
            "krx_research.cloud_sync.service.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0),
        ) as run:
            service._run("scripts/example.py")

        env = run.call_args.kwargs["env"]
        self.assertEqual(
            [str(root / "src"), "existing-path"],
            env["PYTHONPATH"].split(os.pathsep),
        )

    def test_cloud_menu7_retries_once_after_partial_completion(self) -> None:
        root = Path.cwd()
        credentials = DriveCredentials("id", "secret", "refresh", "folder", "key")
        service = StockDriveSyncService(SyncContext(root, credentials))

        with patch.object(service, "_run", side_effect=[3, 0]) as run:
            service._run_menu7_with_retry("2026-10-12")

        self.assertEqual(2, run.call_count)
        self.assertEqual((0, 3), run.call_args_list[0].kwargs["accepted"])
        self.assertNotIn("accepted", run.call_args_list[1].kwargs)

    def test_public_result_reports_latest_persisted_stage(self) -> None:
        result = StockDriveSyncService._public_result(
            {
                "state": {"reference_date": "2026-10-12"},
                "deltas": [{"reference_date": "2026-10-12"}],
                "completed_stage": "menu5",
            }
        )

        self.assertEqual("menu5", result["completed_stage"])

    def test_completed_menu_is_not_run_again(self) -> None:
        self.assertTrue(StockDriveSyncService._stage_completed("menu5", "menu5"))
        self.assertTrue(StockDriveSyncService._stage_completed("menu7", "menu5"))
        self.assertFalse(StockDriveSyncService._stage_completed("", "menu5"))
        self.assertFalse(StockDriveSyncService._stage_completed("menu5-partial", "menu5"))

    def test_menu5_batches_checkpoint_and_finish(self) -> None:
        root = Path.cwd()
        credentials = DriveCredentials("id", "secret", "refresh", "folder", "key")
        service = StockDriveSyncService(SyncContext(root, credentials))
        metadata = {"delta_folder_id": "deltas"}

        connection = MagicMock()
        connection.__enter__.return_value = connection
        with patch.object(service, "_run", side_effect=[0, 0, 4]) as run, patch.object(
            service, "_publish_recovery_checkpoint",
            side_effect=[
                ({**metadata, "menu5_next_offset": 100}, {"stage": "menu5-partial"}),
                ({**metadata, "menu5_next_offset": 200}, {"stage": "menu5-partial"}),
            ],
        ) as partial, patch.object(
            service, "_publish_checkpoint",
            return_value=({**metadata, "completed_stage": "menu5"}, {"stage": "menu5"}),
        ) as final, patch(
            "krx_research.cloud_sync.service.open_cloud_connection", return_value=connection
        ), patch("krx_research.cloud_sync.service.menu5_complete", return_value=True):
            result_metadata, checkpoints = service._run_menu5_checkpointed(
                object(), metadata, root, "db", date(2026, 10, 12), "abcdef123456"
            )

        self.assertEqual(3, run.call_count)
        self.assertEqual(2, partial.call_count)
        self.assertEqual(1, final.call_count)
        self.assertEqual("menu5", result_metadata["completed_stage"])
        self.assertEqual(["menu5-partial", "menu5-partial", "menu5"], [c["stage"] for c in checkpoints])

    def test_menu5_zero_rows_cannot_publish_completion(self) -> None:
        root = Path.cwd()
        service = StockDriveSyncService(SyncContext(
            root, DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        connection = MagicMock()
        connection.__enter__.return_value = connection

        with patch.object(service, "_run", return_value=4), patch(
            "krx_research.cloud_sync.service.open_cloud_connection", return_value=connection
        ), patch("krx_research.cloud_sync.service.menu5_complete", return_value=False), patch.object(
            service, "_publish_checkpoint"
        ) as publish:
            with self.assertRaisesRegex(CloudArchiveError, "완료 검증 실패"):
                service._run_menu5_checkpointed(
                    object(), {"delta_folder_id": "deltas"}, root, "db",
                    date(2026, 10, 13), "abcdef123456"
                )

        publish.assert_not_called()

    def test_cloud_menu5_returns_final_checkpoint_rows(self) -> None:
        target = date(2026, 10, 12)
        root = Path.cwd()
        credentials = DriveCredentials("id", "secret", "refresh", "folder", "key")
        service = StockDriveSyncService(SyncContext(root, credentials))
        drive = MagicMock()
        drive.__enter__.return_value = drive
        connection = MagicMock()
        connection.__enter__.return_value = MagicMock()
        metadata = {
            "state": {"id": "state", "name": "state.enc"},
            "completed_stage": "",
        }
        completed = {**metadata, "completed_stage": "menu5"}

        with patch.object(SyncContext, "drive", return_value=drive), patch.object(
            service, "_metadata", return_value=metadata
        ), patch(
            "krx_research.cloud_sync.service.database_conninfo", return_value="db"
        ), patch.object(service, "_verify_download"), patch(
            "krx_research.cloud_sync.service.ArchiveCipher.decrypt"
        ), patch(
            "krx_research.cloud_sync.service.DatabaseArchiveService"
        ), patch(
            "krx_research.cloud_sync.service.open_cloud_connection", return_value=connection
        ), patch.object(
            service, "_apply_cloud_deltas"
        ), patch(
            "krx_research.cloud_sync.service.menu5_complete", return_value=False
        ), patch.object(
            service, "_git_commit", return_value="abcdef123456"
        ), patch.object(
            service,
            "_run_menu5_checkpointed",
            return_value=(completed, [{"stage": "menu5", "delta_rows": 7}]),
        ):
            result = service.cloud_run(target, stage="menu5")

        self.assertEqual("menu5", result["completed_stage"])
        self.assertEqual(7, result["delta_rows"])

    def test_failed_menu5_batch_is_saved_without_advancing_offset(self) -> None:
        root = Path.cwd()
        credentials = DriveCredentials("id", "secret", "refresh", "folder", "key")
        service = StockDriveSyncService(SyncContext(root, credentials))
        metadata = {
            "delta_folder_id": "deltas",
            "menu5_next_offset": 300,
            "menu5_reference_date": "2026-10-12",
        }

        with patch.object(service, "_run", side_effect=[3, 3]), patch.object(
            service, "_publish_recovery_checkpoint",
            return_value=(metadata, {"stage": "menu5-partial"}),
        ) as partial:
            with self.assertRaisesRegex(TransientSourceError, "재개 위치=300"):
                service._run_menu5_checkpointed(
                    object(), metadata, root, "db", date(2026, 10, 12), "abcdef123456"
                )

        self.assertEqual(300, partial.call_args.kwargs["next_offset"])
        self.assertEqual(2, partial.call_count)

    def test_menu5_offset_is_scoped_to_reference_date(self) -> None:
        root = Path.cwd()
        service = StockDriveSyncService(SyncContext(
            root, DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        metadata = {
            "delta_folder_id": "deltas",
            "menu5_next_offset": 2700,
            "menu5_reference_date": "2026-10-12",
        }
        connection = MagicMock()
        connection.__enter__.return_value = connection

        with patch.object(service, "_run", return_value=4) as run, patch.object(
            service,
            "_publish_checkpoint",
            return_value=({**metadata, "completed_stage": "menu5"}, {"stage": "menu5"}),
        ), patch(
            "krx_research.cloud_sync.service.open_cloud_connection", return_value=connection
        ), patch("krx_research.cloud_sync.service.menu5_complete", return_value=True):
            service._run_menu5_checkpointed(
                object(), metadata, root, "db", date(2026, 10, 13), "abcdef123456"
            )

        arguments = run.call_args.args
        self.assertEqual("0", arguments[arguments.index("--ticker-offset") + 1])

    def test_menu5_completion_requires_every_target_code(self) -> None:
        connection = MagicMock()
        connection.execute.return_value.fetchone.return_value = {
            "targets": 2674,
            "completed": 2673,
        }
        self.assertFalse(
            menu5_complete(connection, date(2026, 10, 13))
        )

        connection.execute.return_value.fetchone.return_value["completed"] = 2674
        self.assertTrue(
            menu5_complete(connection, date(2026, 10, 13))
        )
        self.assertIn("cloud_stock_universe", connection.execute.call_args.args[0])

    def test_cloud_stages_use_dedicated_runner(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        connection = MagicMock()
        connection.__enter__.return_value = connection
        with patch.object(service, "_run", side_effect=[4, 0]) as run, patch(
            "krx_research.cloud_sync.service.open_cloud_connection", return_value=connection
        ), patch("krx_research.cloud_sync.service.menu5_complete", return_value=True), patch.object(
            service, "_publish_checkpoint",
            return_value=({}, {"stage": "menu5", "delta_rows": 1}),
        ):
            service._run_menu5_checkpointed(
                object(), {}, Path.cwd(), "db", date(2026, 10, 15), "abc"
            )
            service._run_menu7_with_retry("2026-10-15")

        self.assertEqual("scripts/run_cloud_xing_stage.py", run.call_args_list[0].args[0])
        self.assertEqual("scripts/run_cloud_xing_stage.py", run.call_args_list[1].args[0])
        self.assertEqual("5", run.call_args_list[0].args[2])
        self.assertEqual("7", run.call_args_list[1].args[2])

    def test_sync_acknowledgement_never_deletes_drive_files(self) -> None:
        root = Path.cwd()
        service = StockDriveSyncService(SyncContext(
            root, DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock(root_folder_id="folder")
        metadata = {
            "delta_folder_id": "deltas",
            "deltas": [
                {"id": "old", "reference_date": "2026-09-01"},
                {"id": "kept", "reference_date": "2026-10-01"},
            ]
        }
        synced = service._acknowledge_local_sync(drive, metadata)

        self.assertEqual("2026-10-01", synced)
        drive.delete.assert_not_called()
        self.assertNotIn("local_synced_through", metadata)
        self.assertEqual(["old", "kept"], [item["id"] for item in metadata["deltas"]])
        self.assertEqual("local-sync.json", drive.write_json.call_args.kwargs["name"])
        self.assertEqual(
            "2026-10-01", drive.write_json.call_args.args[0]["synced_through"]
        )

    def test_sync_acknowledgement_never_moves_backward(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock(root_folder_id="folder")
        drive.read_json.return_value = {
            "format_version": 1, "synced_through": "2026-10-14"
        }

        synced = service._acknowledge_local_sync(
            drive, {"deltas": [{"reference_date": "2026-10-13"}]}
        )

        self.assertEqual("2026-10-14", synced)
        self.assertEqual(
            "2026-10-14", drive.write_json.call_args.args[0]["synced_through"]
        )

    def test_cleanup_prefers_separate_local_acknowledgement(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock(root_folder_id="folder")
        drive.__enter__.return_value = drive
        drive.read_json.return_value = {
            "format_version": 1, "synced_through": "2026-10-14"
        }
        metadata = {
            "state": {"reference_date": "2026-10-14"},
            "local_synced_through": "2026-10-13",
            "stage_dates": {"2026-10-14": "menu7"},
            "deltas": [{"id": "new", "reference_date": "2026-10-14"}],
        }
        with patch.object(SyncContext, "drive", return_value=drive), patch.object(
            service, "_metadata", return_value=metadata
        ):
            result = service.cleanup_synced(date(2026, 10, 14))

        self.assertEqual("ready-to-delete", result["status"])

    def test_manual_cleanup_deletes_only_synced_menu7_deltas(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock(root_folder_id="folder")
        drive.__enter__.return_value = drive
        metadata = {
            "state": {"reference_date": "2026-10-14"},
            "local_synced_through": "2026-10-14",
            "stage_dates": {"2026-10-13": "menu7", "2026-10-14": "menu7"},
            "deltas": [
                {"id": "old", "reference_date": "2026-10-13"},
                {"id": "new", "reference_date": "2026-10-14"},
            ],
        }
        with patch.object(SyncContext, "drive", return_value=drive), patch.object(
            service, "_metadata", return_value=metadata
        ):
            planned = service.cleanup_synced(date(2026, 10, 13))
            deleted = service.cleanup_synced(date(2026, 10, 13), confirmed=True)

        self.assertEqual("ready-to-delete", planned["status"])
        self.assertEqual("deleted", deleted["status"])
        drive.delete.assert_called_once_with("old")
        self.assertEqual(["new"], [item["id"] for item in metadata["deltas"]])
        drive.write_json.assert_called_once()

    def test_manual_cleanup_checkpoints_each_exact_deletion(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock(root_folder_id="folder")
        drive.__enter__.return_value = drive
        metadata = {
            "state": {"reference_date": "2026-10-14"},
            "local_synced_through": "2026-10-14",
            "stage_dates": {"2026-10-13": "menu7", "2026-10-14": "menu7"},
            "deltas": [
                {"id": "first", "reference_date": "2026-10-13"},
                {"id": "second", "reference_date": "2026-10-14"},
            ],
        }
        snapshots = []
        drive.write_json.side_effect = lambda document, **_: snapshots.append(
            [item["id"] for item in document["deltas"]]
        )
        with patch.object(SyncContext, "drive", return_value=drive), patch.object(
            service, "_metadata", return_value=metadata
        ):
            service.cleanup_synced(date(2026, 10, 14), confirmed=True)

        self.assertEqual(["first", "second"], [call.args[0] for call in drive.delete.call_args_list])
        self.assertEqual([["second"], []], snapshots)

    def test_manual_cleanup_rejects_unapplied_date(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        drive = MagicMock()
        drive.__enter__.return_value = drive
        with patch.object(SyncContext, "drive", return_value=drive), patch.object(
            service, "_metadata", return_value={
                "state": {"reference_date": "2026-10-14"},
                "local_synced_through": "2026-10-13",
                "deltas": [],
            }
        ):
            with self.assertRaisesRegex(CloudArchiveError, "로컬 반영"):
                service.cleanup_synced(date(2026, 10, 14), confirmed=True)

    def test_update_local_verifies_second_pass_is_idempotent(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        with patch.object(service, "sync_local", side_effect=[
            {"applied": ["batch"], "already_applied": [], "synced_through": "2026-10-14"},
            {"applied": [], "already_applied": ["batch"], "synced_through": "2026-10-14"},
        ]) as sync:
            result = service.update_local()

        self.assertEqual("verified", result["status"])
        self.assertEqual(["batch"], result["applied"])
        self.assertEqual(["batch"], result["already_applied"])
        self.assertEqual("not-requested", result["cleanup"]["status"])
        self.assertEqual(2, sync.call_count)

    def test_update_local_cleans_only_after_idempotence_and_explicit_confirmation(self) -> None:
        service = StockDriveSyncService(SyncContext(
            Path.cwd(), DriveCredentials("id", "secret", "refresh", "folder", "key")
        ))
        passes = [
            {"applied": ["batch"], "already_applied": [], "synced_through": "2026-10-14"},
            {"applied": [], "already_applied": ["batch"], "synced_through": "2026-10-14"},
        ]
        with patch.object(service, "sync_local", side_effect=passes), patch.object(
            service, "cleanup_synced", return_value={"status": "deleted", "file_count": 1}
        ) as cleanup:
            result = service.update_local(cleanup_confirmed=True)

        cleanup.assert_called_once_with(date(2026, 10, 14), confirmed=True)
        self.assertEqual("deleted", result["cleanup"]["status"])


if __name__ == "__main__":
    unittest.main()
