& (Join-Path $PSScriptRoot 'REGISTER_RETURN_STUDY_TASK.ps1') `
    -TaskName 'AuderyAI Weekly Gainer Return Study' `
    -Description '평일 20:30 KOSPI200·KOSDAQ150 주간 Top30 사건과 수익률을 멱등 갱신' `
    -Runner 'tools\setup\RUN_WEEKLY_GAINER_STUDY.cmd'
