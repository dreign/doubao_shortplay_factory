$root="C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
Set-Location $root
$py="C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$log="$root\projects\project1\日志\multi_link_test.log"
"== multi S06" | Out-File -Encoding utf8 $log
& $py worker.py project1 multi E02 E02_S06 --force 2>&1 | Out-File -Append -Encoding utf8 $log
"== link S01" | Out-File -Append -Encoding utf8 $log
& $py worker.py project1 link E02 E02_S01 --force 2>&1 | Out-File -Append -Encoding utf8 $log
