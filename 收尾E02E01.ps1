$root = "C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
$py = "C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$log = "$root\projects\project1\日志\finish_E02_E01.log"
Set-Location $root
"==== 收尾开始 $(Get-Date -Format 'HH:mm:ss') ====" | Out-File -Append -Encoding utf8 $log
foreach ($step in @("qc E02", "burn E02", "vo E01", "qc E01", "burn E01")) {
  $parts = $step.Split(" ")
  "---- step: $step @ $(Get-Date -Format 'HH:mm:ss')" | Out-File -Append -Encoding utf8 $log
  & $py worker.py project1 $parts[0] $parts[1] *>> $log
  "---- exit $LASTEXITCODE" | Out-File -Append -Encoding utf8 $log
}
"==== 收尾结束 $(Get-Date -Format 'HH:mm:ss') ====" | Out-File -Append -Encoding utf8 $log
