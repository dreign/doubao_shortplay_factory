$ErrorActionPreference="Continue"
$root="C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
Set-Location $root
$py="C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$log="$root\projects\project1\日志\pi4_e02.log"
"== vo ==" | Out-File -Encoding utf8 $log
& $py worker.py project1 vo E02 2>&1 | Out-File -Append -Encoding utf8 $log
"== qc ==" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 qc E02 2>&1 | Out-File -Append -Encoding utf8 $log
"== burn ==" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 burn E02 2>&1 | Out-File -Append -Encoding utf8 $log
