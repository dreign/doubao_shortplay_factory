$ErrorActionPreference = "Continue"
$py = "C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$dir = "C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
$log = Join-Path $dir "projects\project1\日志\rerun_E01.log"
"==== E01 Pika6 重跑开始 " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " ====" | Out-File -Append -Encoding utf8 $log
$steps = @(
  @("final", "E01", "--force"),
  @("vo", "E01"),
  @("qc", "E01"),
  @("burn", "E01")
)
foreach ($s in $steps) {
  $args = @($py, (Join-Path $dir "worker.py"), "project1") + $s
  "---- step: " + ($s -join " ") + " @ " + (Get-Date -Format "HH:mm:ss") | Out-File -Append -Encoding utf8 $log
  & $py (Join-Path $dir "worker.py") project1 @s *>> $log
  "---- exit " + $LASTEXITCODE | Out-File -Append -Encoding utf8 $log
}
"==== E01 全链路结束 " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " ====" | Out-File -Append -Encoding utf8 $log
