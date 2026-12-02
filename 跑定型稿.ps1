$root="C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
Set-Location $root
$py="C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$log="$root\projects\project1\日志\定型稿.log"
foreach($n in @('顾北辰','顾夫人','顾老爷子','苏母','苏强','王姨','小美')){
  "=== $n" | Out-File -Append -Encoding utf8 $log
  & $py 人物参考图.py $n 2>&1 | Out-File -Append -Encoding utf8 $log
}
