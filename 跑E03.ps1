$root="C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
Set-Location $root
$py="C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$log="$root\projects\project1\日志\E03_全流程.log"
"== 补首帧 $(Get-Date -Format HH:mm:ss)" | Out-File -Encoding utf8 $log
& $py 批量出缺帧.py E03 2>&1 | Out-File -Append -Encoding utf8 $log
"== final 整集 $(Get-Date -Format HH:mm:ss)" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 final E03 --force 2>&1 | Out-File -Append -Encoding utf8 $log
"== vo $(Get-Date -Format HH:mm:ss)" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 vo E03 2>&1 | Out-File -Append -Encoding utf8 $log
"== qc $(Get-Date -Format HH:mm:ss)" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 qc E03 2>&1 | Out-File -Append -Encoding utf8 $log
"== burn $(Get-Date -Format HH:mm:ss)" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 burn E03 2>&1 | Out-File -Append -Encoding utf8 $log
"== done $(Get-Date -Format HH:mm:ss)" | Out-File -Append -Encoding utf8 $log
