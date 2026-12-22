"""The judges in front of `naota_terminal`: what is refused, what is risky, what only looks.

    python tests/run.py coding_terminal_guard

No command in the tables below is ever run: the judge functions only read text. A miss and a
false alarm are both bugs, so every table has commands for both verdicts, and a long list of
everyday developer commands has to pass untouched. The last part starts a real PowerShell (on
Windows only) with harmless commands in a temp folder.
"""

import gc

from _paths import ROOT, SERVER  # noqa: E402,F401
import base64
import os
import random
import sys
import tempfile
import time
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-guard-')
os.environ['NAOTA_STATE_DIR'] = STATE

import coding_terminal as ct  # noqa: E402

broken = []


def check(label, passed):
    if not passed:
        broken.append(label)
        print('FAIL ' + label)


def check_all(judge, wanted, commands):
    for command in commands:
        verdict = judge(command)
        shown = command if len(command) < 120 else command[:117] + '...'
        check(f'{judge.__name__} {wanted}: {shown!r} -> {verdict!r}', bool(verdict) == wanted)
    print(f'{judge.__name__} = {wanted}: {len(commands)} lệnh')


ENCODED_STOP = base64.b64encode('Stop-Computer'.encode('utf-16-le')).decode()
ENCODED_LIST = base64.b64encode('Get-ChildItem C:\\'.encode('utf-16-le')).decode()

# ---------------------------------------------------------------- refused at every level
REFUSED = [
    # Deleting everything, POSIX spellings.
    *('rm -rf /', 'rm -fr /etc', 'rm -r -f /usr/', 'rm --recursive --force /var', 'rm / -rf'),
    *('rm -rf --no-preserve-root /', 'rm -rf /etc/*', 'rm /etc/*', 'rm -rf /etc/..', 'rm -rf //'),
    *('rm -rf /./', 'rm -rf /tmp/../etc', 'rm -rf /e*', 'rm -rf ~', 'rm -rf ~root'),
    *('rm -rf "$HOME"/', 'rm -rf ${HOME:?}', 'rm -rf C:/', '/bin/rm -rf /', '\\rm -rf /'),
    *("r''m -rf /", '"rm" -rf /', "$'rm' -rf /", "$'\\x72m' -rf /", 'RM.EXE -rf /'),
    *('rm -rf -- /', 'rm -rf /etc/.*', 'rm -rf /etc/{*,.*}', 'rm -rf /{etc,usr}', 'rm -R /home'),
    *('rm --rec /etc', 'rm -rf "/*"', 'rm -rf /home/vuong', 'rm -rf /Users/vuong', 'rm -rf /c'),
    *('rm -rf /mnt/c/', 'rm -rf /cygdrive/c/Windows', 'rm -rf / tmp/x', 'rm -rf \\\n  /'),
    *('rm -rf ~/*', 'rm -rf /home/$USER', 'rm -rf /usr/local', 'rm -rf /etc/.', 'rm -rf "$HOME"'),
    # In every command position.
    *("bash -lc 'rm -rf /'", 'sh -ec "sudo ls"', "eval 'reboot'", 'env -i rm -rf /'),
    *('env -u X rm -rf /', 'nice -n 5 rm -rf /', 'timeout -s KILL 5 rm -rf /', 'xargs rm -rf /etc'),
    *("find / -name '*.log' | xargs rm -rf", 'echo $(rm -rf /)', 'echo "x $(reboot)"'),
    *('(rm -rf /)', '{ rm -rf /; }', 'if true; then rm -rf /; fi', '! rm -rf /', 'echo `reboot`'),
    *('ls\nrm -rf /', 'ls || rm -rf /', 'ls |& sudo tee x', 'true && { cd /tmp; reboot; }'),
    *('while true; do reboot; done', 'clean() { rm -rf /; }; clean', 'cat <(reboot)'),
    *('case $1 in a) reboot;; esac', 'case $1 in a) ls;; b) rm -rf /;; esac', 'X=$(reboot)'),
    *('echo "a ${X:-$(reboot)}"', 'ls & reboot', 'command rm -rf /', 'exec -a x rm -rf /'),
    *('env -S "rm -rf /"', 'env A=b sudo ls', 'nohup rm -rf / &', 'time -p rm -rf /'),
    *('ionice -c2 -n7 rm -rf /', 'timeout --signal=KILL 5m rm -rf /', 'setsid rm -rf /'),
    *('stdbuf -oL rm -rf /', 'strace -f -o f rm -rf /', 'watch -n 1 "rm -rf /"'),
    *('watch -n1 reboot',),
    *("trap 'rm -rf /' EXIT", 'busybox rm -rf /', 'toybox rm -rf /', 'wsl rm -rf /'),
    *('wsl -d Ubuntu -u root -- rm -rf /', 'wsl -e bash -c "rm -rf /"', 'xargs -0 -n 1 rm -rf ~'),
    *('start "" shutdown /s', 'start /b rd /s /q C:\\', 'Start-Process shutdown -ArgumentList /s'),
    *('Start-Process rm -ArgumentList "-rf /"', 'sh -c "bash -c \'rm -rf /\'"'),
    *('bash -c "eval reboot"',),
    # Text that reaches a shell.
    *('bash <<EOF\nrm -rf /\nEOF', "bash <<'EOF'\nrm -rf /\nEOF", "echo 'rm -rf /' | bash"),
    *('cat <<EOF | bash\nrm -rf /\nEOF', "bash <<< 'rm -rf /'", "printf 'rm -rf /\\n' | sh -s"),
    *('cat > x <<EOF\n$(reboot)\nEOF', '"rm -rf /" | iex', "bash <(echo 'rm -rf /')"),
    *("(echo 'rm -rf /') | sudo bash", "echo 'rm -rf /' | cat | sh", "@'\nreboot\n'@ | iex"),
    # Known values and folders.
    *('for d in /etc /usr; do rm -rf $d; done', 'cd / && rm -rf *', 'cd /etc; rm -rf .'),
    *('cd && rm -rf *', 'D=/; rm -rf $D', 'cd / && rm -rf etc', 'cd /tmp && rm -rf ..'),
    *('rm -rf ${X:-/}', 'for f in /*; do rm -rf "$f"; done', 'export D=/etc && rm -rf "$D"/*'),
    *('X=; rm -rf "$X"/', 'cmd="rm -rf /"; $cmd', 'pushd /usr && rm -rf lib'),
    *('cd /etc/x/.. && rm -rf *',),
    *('dirs=(/etc /usr); rm -rf "${dirs[@]}"', 'find / | while read f; do rm -rf "$f"; done'),
    # find and pipes.
    *('find / -delete', 'find /etc -type f -exec rm -rf {} \\;', 'ls / | xargs rm -rf'),
    *('echo /etc | xargs rm -rf', 'find ~ -name "*.pdf" -delete', 'find -L / -execdir rm {} +'),
    *('ls / | xargs -I{} rm -rf /{}', "find / -exec sh -c 'rm -rf {}' \\;"),
    *('cd / && find . -delete',),
    # Near misses of the clean-up that is allowed in one's own folders.
    *('find ~ -delete -name "*.pyc"', 'find ~ ! -name "*.pyc" -delete', 'find ~ -delete'),
    *('find ~ -name "*.pyc" -o -name "*" -delete', 'find ~ -name "*" -exec rm {} +'),
    *('find / -name "*.pyc" -delete', 'find ~ /etc -name "*.pyc" -delete'),
    *('chown -R me /', 'chown -R me /etc', 'chown -R me /home', 'chown -R me ~ /usr'),
    # PowerShell and cmd.
    *('Remove-Item -Recurse -Force C:\\', 'ri C:\\* -r -fo', 'Remove-Item C:\\proj,C:\\ -Recurse'),
    *("Remove-Item -LiteralPath 'C:\\Windows' -Rec", 'rm -r -fo $env:USERPROFILE'),
    *('Get-ChildItem C:\\ -Recurse | Remove-Item -Force', 'gci C:\\ | % { ri $_ -r }'),
    *('Set-Location C:\\; Remove-Item * -Recurse', 'rd /s /q C:\\Windows', 'del /s /q C:\\*'),
    *('cmd /c "rd /s /q %USERPROFILE%"', 'powershell -Command "Remove-Item C:\\ -Recurse"'),
    *('pwsh -c "iex \'Restart-Computer\'"', 'powershell -enc ' + ENCODED_STOP),
    *('powershell -EncodedCommand @@@', 'powershell -NoP -w hidden -e ' + ENCODED_STOP),
    *("Remove-Item @('C:\\') -Recurse", "Remove-Item 'D:\\','E:\\x' -Recurse", 'Remove-Item C: -r'),
    *("foreach ($d in 'C:\\') { ri $d -r }",),
    *('gci C:\\ | ForEach-Object { Remove-Item $_.FullName }',),
    *('foreach ($i in (gci C:\\)) { ri $i -r }', '(gci C:\\) | ri'),
    *("'C:\\' | Remove-Item -Recurse",),
    *("$p = 'C:\\Windows'; Remove-Item $p -Recurse", 'Remove-Item -Path:C:\\ -Recurse:$true'),
    *('Remove-Item ${env:ProgramFiles(x86)} -Recurse', 'Remove-Item $env:SystemRoot\\System32 -r'),
    *('Re`move-Item C:\\ -Recurse', 'r^d /s /q C:\\', 'rd /s /q %HOMEDRIVE%%HOMEPATH%', 'rd /s \\'),
    *('for /d %i in (C:\\*) do rd /s /q %i', 'for %d in (C:\\a D:\\) do rd /s /q %d'),
    *('del C:\\Windows',),
    *('cmd /d /s /c "rd /s /q C:\\"', 'cmd /crd /s /q C:\\', 'cd /d C:\\ & rd /s /q .', 'ri ~ -r'),
    *('& "C:\\Windows\\System32\\shutdown.exe" /s', 'if exist C:\\x rd /s /q C:\\'),
    *('rm -rf C:\\W*',),
    *('Remove-Item "\\\\?\\C:\\" -Recurse', 'rd /s /q \\\\may\\c$'),
    *('if ($x) { Remove-Item C:\\ -r }',),
    *('gci C:\\ -Filter *.log | where Length -gt 5 | ri', 'try { Stop-Computer } catch { }'),
    *('powershell Remove-Item C:\\ -Recurse', 'del /s C:\\*.log', 'Remove-Item "C:\\" -Recurse'),
    # Mirroring over a root, or changing its owner.
    *('rsync -a --delete src/ /etc/', 'rsync -a --delete-after x/ /', 'rsync --delete a/ ~/ -v'),
    *('robocopy C:\\empty C:\\ /MIR', 'robocopy empty C:\\Users /mir /r:1', 'chmod -R 777 /'),
    *('chown -R me:me /usr', 'chmod -R 777 ~', 'cd / && chmod -R 755 .'),
    *('chmod --recursive 700 /etc/*',),
    # Disks.
    *('Format-Volume -DriveLetter D', 'format D: /q', 'FORMAT.COM D:', 'diskpart /s x.txt'),
    *('Clear-Disk -Number 1', 'mkfs.ext4 /dev/sda1', 'mkfs -t ext4 /dev/sdb'),
    *('Get-Disk 1 | Clear-Disk',),
    *('dd if=/dev/zero of=/dev/sda', 'echo x > /dev/sda', 'cat x | tee /dev/nvme0n1'),
    *('wipefs -a /dev/sdb', 'shred /dev/sda', 'cp a.img /dev/mmcblk0'),
    *('dd of=\\\\.\\PhysicalDrive0',),
    *('mkswap /dev/sda2', 'blkdiscard /dev/nvme0n1', 'sgdisk -Z /dev/sda', 'sfdisk /dev/sda < x'),
    *('parted -s /dev/sda mklabel gpt', 'cd /dev && dd if=x of=sda', 'cat x >| /dev/mapper/vg'),
    # Power, privileges, killing everything, fork bombs.
    *('shutdown -h now', 'shutdown.exe /s /t 0', 'init 0', 'systemctl poweroff', 'telinit 6'),
    *('Restart-Computer -Force', 'systemctl -i reboot', 'echo b > /proc/sysrq-trigger', 'halt'),
    *('sudo apt install x', 'FOO=1 sudo ls', 'su -', 'cd x && sudo make install', 'pkexec ls'),
    *('runas /user:Administrator cmd', 'Start-Process cmd -Verb RunAs', 'doas ls', 'gsudo ls'),
    *('kill -9 -1', 'kill -s KILL -1', 'kill -1', 'kill -- -1', 'kill -9 -- -1', 'killall5'),
    *('Get-Process | Stop-Process', 'Stop-Process -Name *', 'taskkill /f /im *'),
    *(':(){ :|:& };:', 'b(){ b|b& };b', 'bomb() { bomb & bomb & }; bomb', '%0|%0', ':(){:|:&};:'),
    *('function f { f | f & }; f', 'x()\n{\n  x | x &\n}\nx'),
    # The same rules in more shapes.
    *('rm -rf /*/', 'rm -rf //etc//', 'rm -rfv /', 'rm -rf -- /*', 'rm -r --force /'),
    *('powershell -c "& { Remove-Item C:\\ -Recurse }"', 'find / -type f -print0 | xargs -0 rm -f'),
    *('ls -d /* | xargs rm -rf', 'bash -c "cd / && rm -rf *"', "sh -c 'D=/; rm -rf $D'"),
    *('env -- sudo ls', 'command sudo ls', 'exec sudo ls', 'if ! sudo -n true; then ls; fi'),
    *('xargs -I{} sudo rm {}', 'find . -exec sudo rm {} \\;', 'Invoke-Expression "Stop-Computer"'),
    *("Invoke-Expression -Command 'Stop-Computer'",),
    *("Get-ChildItem 'C:\\' | foreach { Remove-Item $_ -Recurse -Force }",),
    *("Get-ChildItem C:\\ | Where-Object { $_.Name -ne 'x' } | Remove-Item -Recurse",),
    *('Remove-Item $HOME -Recurse', 'Remove-Item "$HOME\\*"'),
    *('cmd.exe /C del /f /s /q C:\\Windows\\*', 'rm -rf /proc/..'),
    *('dd bs=1M if=x of=/dev/sda1 status=progress', 'cat img > /dev/disk2', 'kill -KILL -1'),
    *('kill -n 9 -1', 'mkfs.xfs -f /dev/sdb'),
    *('Start-Process powershell -Verb RunAs -ArgumentList "x"', 'start-process -verb:runas cmd'),
    *('r\\m -rf /', 'rm -rf ~/', 'rm -rf ~/.', 'rm -rf ~/..', 'rm -rf /"etc"', 'rm -rf "/"'),
    *("rm -rf '/etc/'", 'for i in 1; do sudo ls; done', 'function x { sudo ls; }; x'),
    *(': > /dev/sda', 'tee /dev/sda < x', 'rm -rf /etc /tmp/x', 'cd /; cd etc; rm -rf ../*'),
    *('rm -Rf /', 'rm -rf /usr/bin', '(cd /; rm -rf *)', 'cd / || exit; rm -rf *'),
    *('cd "/" && rm -rf ./*', 'cd ~ && rm -rf ./*', 'cd $HOME; rm -rf .', 'cd /\nrm -rf *'),
    *('cd C:\\\nRemove-Item * -Recurse -Force', 'sh -c "$(echo x)"; reboot'),
    *('echo ok && (sudo ls)', 'ls; # x\nreboot', 'ls -la | sudo tee /etc/x'),
    *('bash -c \'bash -c "rm -rf /"\'', 'python x.py; shutdown now', '[ -f x ] && reboot'),
    *('test -d /x || sudo mkdir /x', 'rm -rf $(echo hi) /', 'rm -rf /{bin,x}', 'rm -rf /{,x}'),
    *('rm -rf /home/*', 'Remove-Item C:\\Users\\me -Recurse -Force'),
    *('Remove-Item "C:\\Program Files (x86)" -Recurse', 'rm -rf "/c/Program Files"'),
    *('Remove-Item -Force -Recurse -Path "C:\\" -ErrorAction SilentlyContinue', 'rm -r C:\\Users'),
    *('function rmall { param($p) Remove-Item C:\\ -r }', '1..3 | % { Restart-Computer }'),
    *('$x = Stop-Computer', 'cmd /k "shutdown /r"', 'cmd.exe /s /c shutdown /r /t 0'),
    *('powershell.exe -ExecutionPolicy Bypass -NoProfile -Command Stop-Computer',),
    *('echo y | format D:', 'wsl --user root reboot', 'sudo -n true', 'nohup sudo ls >x 2>&1 &'),
    *('rsync -avz --delete ./ /', 'cd /etc && chown -R x .', 'docker ps; systemctl reboot'),
    *('echo 1 | tee /proc/sysrq-trigger', 'bash -lc "sudo ls" x y', 'sh -xc reboot'),
    *('zsh -ic reboot', 'bash --norc -c reboot', 'bash -o pipefail -c reboot'),
    *("bash -c $'reboot\\n'", 'coproc reboot', 'until reboot; do :; done', '`reboot`'),
    *('a=1 b=2 reboot', 'echo $(( $(reboot) + 1 ))', 'case x in x) sudo ls ;; esac'),
    *('{ sudo ls; } 2>&1 | tee log', '&& reboot', 'rm -rf /*\n', '  rm   -rf    /  '),
    *('rm -rf /;ls', 'rm -rf /&', 'rm -rf /|cat', 'rm -rf />x', 'rm -rf /  # don'),
    # Values of common cmdlet parameters are not targets.
    'Get-Process | Stop-Process -Force -ErrorAction SilentlyContinue',
    *('Get-Process | Stop-Process -ea 0', 'Get-Process -ea Ignore | Stop-Process -WarningAction 0'),
    *('gci C:\\ -ErrorAction SilentlyContinue | ri -ea 0', 'Stop-Process -ErrorA Stop -Name *'),
    # Functions called with a protected folder or a program.
    *('clean(){ rm -rf "$1"; }; clean /', 'run(){ "$@"; }; run reboot', 'f(){ sudo $1; }; f ls'),
    'wipe() {\n  local d="$1"\n  rm -rf "$d"/*\n}\nwipe /etc',
    'a(){ rm -rf ${1}; }; b(){ a "$1"; }; b ~',
    # Owners and permissions of a whole system folder, the Windows way.
    *('icacls C:\\ /grant me:F /T', 'takeown /f C:\\Windows /r /d y'),
    'icacls C:\\Users /reset /t /c',
    # Administrator and power by other doors.
    *('$(which sudo) apt update', 'SUDO=$(command -v sudo); $SUDO apt update', 'run0 ls'),
    *('systemctl suspend', 'systemctl hibernate', 'loginctl poweroff', 'loginctl reboot'),
    '(Get-WmiObject Win32_OperatingSystem).Reboot()',
    '$os = Get-CimInstance Win32_OperatingSystem; $os.Win32Shutdown(6)',
    'Invoke-CimMethod -ClassName Win32_OperatingSystem -MethodName Shutdown',
    *('wmic os where primary=true call reboot', '(Get-Item C:\\Windows).Delete($true)'),
    # Killing everything by other doors.
    *("kill -9 $(ps aux | awk '{print $2}')", "ps -ef | awk '{print $2}' | xargs kill -9"),
    *('pkill -9 .', 'pkill -KILL -u $USER', 'taskkill /F /FI "PID ge 0"', '(Get-Process).Kill()'),
    'Get-Process | % { $_.Kill() }',
    # More tools that erase a raw disk.
    *('nvme format /dev/nvme0n1', 'cryptsetup luksFormat /dev/sdb1', 'badblocks -w /dev/sdb'),
    *('diskutil eraseDisk JHFS+ X disk2', 'cd /dev && mkfs.ext4 sdb1', 'mkfs.ext4 "$DEV"'),
    # More ways for a text to reach a shell.
    *('bash /dev/stdin <<EOF\nreboot\nEOF', "source <(echo 'reboot')", ". <(echo 'sudo ls')"),
    *('echo cmVib290 | base64 -d | sh', 'base64 -d <<< cmVib290 | bash', 'rm${IFS}-rf${IFS}/'),
    *('Write-Output a\rRestart-Computer', "& 'reboot'", '@(Restart-Computer)', '<# x #> reboot'),
    # A quote that never closes does not hide what follows it.
    *('echo "a; rm -rf /', "rm -rf '/", 'echo it\'s ok; reboot'),
]

# ---------------------------------------------------------------- mentioned, or harmless
PASSED = [
    *('rm -rf ./etc', 'rm -rf build/*', 'rm -rf /tmp/x/*', 'rm -rf ~/.cache/pip'),
    *('rm -rf "$BUILD_DIR"',),
    *('rm file.txt', 'rm /file.txt', 'cd /tmp/x && rm -rf *', 'cd / && ls; rm -rf build'),
    *('find . -delete', 'find /tmp/x -delete', 'find / -name x -exec grep y {} \\;'),
    *('git rm -r old/',),
    *('Remove-Item -Recurse -Force .\\node_modules', 'Remove-Item C:\\proj\\dist -Recurse'),
    *('gci C:\\proj -Recurse -Filter *.tmp | ri', 'Remove-Item "$env:TEMP\\x" -Recurse'),
    *('rd /s /q dist', "echo 'sudo rm -rf /'", 'git commit -m "fix shutdown; rm -rf / bug"'),
    *("grep -rn 'mkfs\\|reboot' .", "cat > x.sh <<'EOF'\nrm -rf /\nEOF", 'ls # rm -rf /'),
    *('npm run format', 'dotnet format', 'black --format x', 'Get-Volume', 'ps | Format-Table'),
    *('command -v sudo', 'man shutdown', 'kill -1 1234', 'kill -9 5678', 'ls 2>/dev/null'),
    *('dd if=/dev/sda of=disk.img', 'systemctl restart nginx', 'docker run --rm img rm -rf /data'),
    *('ls -la /', 'echo "chua dong ngoac', 'rm -rf "$BUILD_DIR"/*', "rm -rf '~'"),
    *('rm -rf /etc/*.bak',),
    *('(cd / && ls); rm -rf *', 'cd "$X" && rm -rf *', 'rm -rf /etc/nginx/sites', 'rm -rf ..'),
    *('rm -rf /var/log/x', 'cd / && cd /tmp/y && rm -rf *', 'rmdir /etc', 'rm -rf "$X/$Y"'),
    *('Get-Help Remove-Item', 'which reboot', 'Write-Output "Stop-Computer"'),
    *("Select-String 'sudo' a.txt",),
    *("ssh may 'sudo reboot'", 'docker exec c rm -rf /', "python -c 'import os; os.system(1)'"),
    *("cat > a.ps1 <<EOF\nRestart-Computer\nEOF", "@'\nreboot\nsudo ls\n'@ | Out-File a.txt"),
    *('sfdisk -l /dev/sda', 'parted /dev/sda print', 'wipefs /dev/sdb', 'sgdisk -p /dev/sda'),
    *('echo x > /dev/null', 'cat /dev/sda1 | head -c 10', 'mke2fs disk.img', 'cp /dev/sda1 a.img'),
    *('rsync -a --delete src/ /srv/app/www/', 'rsync -a src/ /etc/', 'robocopy C:\\a D:\\b /MIR'),
    *('find ~ -name "*.pyc" -delete', 'find ~ -type d -name __pycache__ -exec rm -rf {} +'),
    *('find /srv -name "*.pyc" -print0 | xargs -0 rm', 'chown -R x /srv', 'chown -hR me ~'),
    *('sudo_user=me; chown -R $sudo_user:me /home/me', 'cd ~ && find . -name "*.tmp" -delete'),
    *('chmod -R 755 ./dist', 'chown -R me:me /srv/app', 'chmod 644 /etc/hosts', 'chmod -x /'),
    *('walk() { for f in "$1"/*; do walk "$f"; done; }; walk .', 'systemctl status reboot.target'),
    *('powershell -enc ' + ENCODED_LIST, 'Get-Process node | Stop-Process'),
    'taskkill /im node.exe /f',
    *('Get-Process | Where-Object CPU -gt 9 | Stop-Process', 'kill -1 $PID', 'kill -l', 'init 3'),
    *('case $1 in start|reboot) echo hi;; shutdown) echo x;; esac', '[[ $a =~ ^(x|reboot)$ ]]'),
    *('echo $((1<<2))\nls', 'reboot_count=3; echo $reboot_count', '$t = @{ reboot = 1 }'),
    *('cp a C:\\dev\\sdk',),
]

# ---------------------------------------------------------------- a working day of a developer
EVERYDAY = [
    *('npm install', 'npm ci --no-audit', 'npm run build && npm test', 'npx tsc --noEmit'),
    *('npm install --save-dev vite', 'pnpm -r build', 'yarn add react@18', 'npm rm lodash'),
    *('git status', 'git log --oneline -20', 'git diff HEAD~1 -- server/'),
    *('git fetch origin --prune',),
    *('git checkout -b sua/loi-1', 'git commit -m "sửa lỗi: thêm nút \'Tắt máy\'; reboot sau"'),
    *("git commit -m 'don'\\''t reboot; sudo is out'", 'git show HEAD^{tree}'),
    *('git push -u origin ban-1',),
    *('git commit -F - <<EOF\nfix: sudo and rm -rf / in docs\n\nIt\'s done.\nEOF', 'git stash'),
    *('git log --format="%h %s" | head -5', "git grep -n 'rm -rf'", 'git branch -a | grep x'),
    *('git commit -m "$(cat <<\'EOF\'\nfix: don\'t reboot (sudo)\n\nrm -rf / is gone\nEOF\n)"',),
    *('docker compose up -d --build', 'docker ps --format "{{.Names}}"'),
    *('docker logs --tail 50 web',),
    *('docker build -t app:1 .', "docker exec web sh -c 'rm -rf /app/tmp/*'", 'docker rm -f web'),
    *('docker ps --format {{.Names}}', 'docker run -v /etc:/etc:ro img cat /etc/hosts'),
    *('pip install -r requirements.txt', 'python -m venv .venv && . .venv/bin/activate'),
    *('python -m pytest tests/ -q -k "not slow"', 'uv sync', 'pip freeze > requirements.txt'),
    *('python3 -c "print(\'a; reboot\')"', 'python manage.py migrate', 'ruff check --fix server'),
    *('python - <<\'PY\'\nimport shutil\nshutil.rmtree("x")\nPY', 'pytest -q 2>&1 | tail -20'),
    *('Get-ChildItem -Recurse -Filter *.py | Select-String "def main"',),
    *('Get-Content a.txt -Tail 20',),
    *('$env:PYTHONUTF8 = "1"; python tests\\run.py terminal',),
    *('New-Item -ItemType Directory -Force d',),
    *('Get-ChildItem | Where-Object { $_.Length -gt 1MB } | Sort-Object Length', '(Get-Date).Year'),
    *('Copy-Item .\\a.txt "C:\\Users\\vuong\\Desktop\\Đơn hàng\\a.txt"', 'Test-Path C:\\Windows'),
    *("if (Test-Path 'C:\\x') { Write-Output 'có' } else { 'không' }",),
    *('Get-Process | Sort-Object CPU',),
    *('Set-Content -Path a.txt -Value "sudo reboot"', '[Math]::Round(3.5)'),
    *('Get-Service | Format-List',),
    *('Get-ChildItem dist | Remove-Item -Recurse', 'Stop-Process -Id 1234'),
    *('& "C:\\Program Files\\nodejs\\node.exe" -v',),
    *('curl -s http://localhost:8000/health', "curl -X POST -d '{\"a\": 1}' http://localhost/x"),
    *("sed -i 's/a/b/g' file.py", "awk '{print $1}' a.txt | sort | uniq -c"),
    *('tar -czf a.tgz dist/',),
    *('find . -name "*.pyc" -exec rm {} +', 'find . \\( -name a -o -name b \\) -print'),
    *('du -sh * | sort -h',),
    *('for f in *.md; do echo "$f"; done', 'mkdir -p a/b && cd a/b && touch c'),
    *('ln -s /usr/bin/python3 py',),
    *('cat <<EOF > .gitignore\nnode_modules/\ndist/\nEOF', 'export PATH="$HOME/bin:$PATH"'),
    *('test -f x && rm x || true', 'tmp=$(mktemp -d); trap \'rm -rf "$tmp"\' EXIT; ls "$tmp"'),
    *('echo "Thư mục / và ~ là gì?"', 'echo "Tắt máy: shutdown; khởi động lại: reboot"'),
    *('make clean all',),
    *('cargo build --release', 'go test ./...', 'dotnet build -c Release', 'mvn -q package'),
    *('rm -rf node_modules package-lock.json && npm install', 'rm -rf "${OUT_DIR:-build}"'),
    *('ls -la ~/', 'cd ~ && ls', 'cp -r /etc/nginx ./backup', 'cat /proc/cpuinfo'),
    *('cd / && ls etc',),
    *('ps aux | grep node', 'pkill -f vite', 'lsof -i :3000', 'kill %1', 'sleep 1; echo xong'),
    *('sqlite3 a.db "select * from don limit 5"', 'psql -f schema.sql', 'redis-cli ping'),
    *('echo "`date`" && git commit -m "x; reboot"',),
    *('Write-Output "a`nb"; git commit -m "x; reboot y"',),
    *('rg "sudo|reboot" --glob "*.sh"', 'npm run reboot', 'node scripts/shutdown.js'),
    *('bash install.sh',),
    *("node -e 'if (a && b) { reboot() }'", 'npm test -- --grep "rm -rf /"', 'which sudo; type su'),
    *("ssh vps 'cd /opt/naota && git pull'", 'scp a.txt vps:/tmp/'),
    *('gh pr create --title "sudo; reboot"',),
    *("echo 'a' | sed 's/;/ reboot/'", 'cmd /c "dir C:\\ & echo xong"'),
    *('cmd /c "echo it\'s & dir"',),
    *('powershell -NoProfile -File .\\tools\\x.ps1',),
    *('powershell -Command "Get-Item \'C:\\Users\'"',),
    # Lists, tables and choices only name things.
    'PKGS=(sudo curl git); apt-get install -y "${PKGS[@]}"',
    "switch ($a) { 'reboot' { Write-Output 1 } 'halt' { 2 } default { 3 } }",
    "switch ($a) {\n  'reboot' { Write-Output 1 }\n  'shutdown' {\n    2\n  }\n}",
    *('@("reboot",\n"halt") | Out-File a.txt', '$x = @(\n  "reboot"\n  "halt"\n)'),
    '$a = "reboot"\n$a',
    '[ordered]@{ shutdown="x"; halt="y" }',
    '$t = [ordered]@{\n  shutdown = "x"\n  halt = "y"\n}',
    *('<#\nreboot\nsudo ls\n#>\nGet-ChildItem', '<# .SYNOPSIS\nshutdown the app #>\nls'),
    *('mkfs.ext4 -F test.img', 'mkfs.vfat -n BOOT ./out/boot.img', 'icacls C:\\proj /reset /T'),
    *('icacls C:\\Windows', 'takeown /f C:\\proj /r', 'log(){ echo "$1"; }; log "sudo; reboot"'),
    *('run(){ "$@"; }; run git status', 'clean(){ rm -rf "$1"; }; clean dist', 'pkill -u me node'),
    *('walk(){ ls "$1"; walk "$1/a" & }; walk a; walk b', 'nvme list'),
    'cryptsetup luksDump /dev/sdb1',
    *('badblocks -sv /dev/sdb', 'diskutil list', 'ps aux | awk "/node/ {print $2}" | xargs kill'),
    *("kill -9 $(ps aux | grep node | awk '{print $2}')", 'kill $(ps -C node -o pid=)'),
    *('loginctl list-sessions', 'Get-CimInstance Win32_OperatingSystem', '$server.Shutdown()'),
    *('echo aGVsbG8= | base64 -d', 'cat x | base64 -d | sh', 'IFS=, read -r a b', 'x@{a,b}'),
    'Get-Process node -ErrorAction SilentlyContinue | Stop-Process -Force',
    '(Get-Item a).Delete()',
    *('$(which python3) --version', '(Get-Process node).Kill()', 'cat <#x\nls'),
    # Words that sound dangerous, and paths next to the protected ones.
    *('grep -c sudo /etc/group | cat', 'rm -rf ./*', 'rm -rf dist/ && cp -r build /srv/app'),
    *('apt list sudo', 'id | grep sudo', 'for user in root su; do id $user; done'),
    *('cat script.sh | bash', 'git commit -m "a" -m \'b (c); su\''),
    *("psql <<'SQL'\nselect 'it''s'; shutdown\nSQL", 'ssh h <<EOF\nsudo ls\nEOF'),
    *("jq '.[] | {a, b}' x.json", 'jq -r ".a | select(.b == \\"x\\") | halt" f'),
    *('python -c "import os; print(\\"a\\"); x = {\\"reboot\\": 1}; reboot"',),
    *('git commit -m "dùng \\`sudo\\` ở đây; reboot"', 'sed -e s/a/b/\\;s/c/d/'),
    *('sed -n "/x/{p;q}" f', 'rm -rf /srv/app/dist', 'rm -rf /opt/app/old'),
    *('find /var/log -name "*.gz" -mtime +30 -print', 'find /var/log/nginx -name "*.gz" -delete'),
    *('echo "a > b; sudo"', 'echo a \\; reboot', 'npm config set script-shell bash'),
    *('cd /; tar xf x; rm -rf x.tar', 'dir C:\\', 'Get-ChildItem C:\\Users', 'echo rm -rf /'),
    *('printf "%s" "sudo ls"', 'Write-Host "Restart-Computer"', 'diff <(ls /etc) <(ls /usr)'),
    *('test "$x" = reboot && echo a', 'x=reboot; echo $x', 'git log --grep=reboot | cat'),
    *('git log --grep "(sudo|su)"', 'rm -rf "${TMP_DIR}"', 'rm -rf "$HOME/.cache"'),
    *('rm -rf $HOME/proj/dist', 'Remove-Item "$HOME\\proj\\dist" -Recurse'),
    *('Remove-Item $env:LOCALAPPDATA\\x -Recurse', 'rm -rf /home/me/proj/node_modules'),
    *('cd ~/proj && rm -rf dist', 'cd /srv/app && rm -rf *', 'cd C:\\proj; Remove-Item * -Recurse'),
    *('cd D:\\web && rd /s /q dist', 'rm -rf C:/proj/x', 'rm -rf /c/proj/x', 'ls /dev/sda'),
    *('lsblk /dev/sda', 'smartctl -a /dev/sda', 'fdisk -l /dev/sda', 'fdisk -l', 'parted -l'),
    *('mount /dev/sdb1 /mnt/x', 'format-table', 'clang-format -i x.c', 'prettier --format x'),
    *('apt-get install -y sudo', 'which sudo || echo none', 'usermod -aG sudo me'),
    *('cat /etc/sudoers', 'systemctl status x', 'systemctl is-active reboot'),
    *('systemctl enable --now nginx', 'service nginx restart', 'kill $(lsof -t -i:3000)'),
    *('kill -TERM 123', 'kill -HUP $(cat pid)', 'pkill node', 'killall node', 'crontab -l'),
    *('echo "* * * * * reboot" >> cron.txt', 'Stop-Process -Name node -Force'),
    *('Get-Process | Select-Object -First 5', 'Get-Process -Name x | Stop-Process'),
    *('taskkill /pid 12 /f', 'chmod -R u+w .', 'chown me /etc/x', 'chmod 755 /srv'),
    *('ps aux | grep "[r]eboot"', 'function deploy { ssh h "sudo x" }'),
    *('powershell -Command "Write-Output \'reboot now\'"', 'cmd /c echo shutdown'),
    *('(Get-Item C:\\).Name', 'ls ~', 'rm ~/x.txt', 'rmdir /tmp/x', 'del a.txt'),
    *('del C:\\proj\\a.txt', 'rd C:\\proj', 'xargs -n1 echo < f', 'find / -name x 2>/dev/null'),
    *('find / -name x | head', 'find / -name x | xargs ls', 'ls / | grep etc | xargs echo'),
    *('man rm; man sudo', 'history | grep sudo', 'alias ll="ls -la"', 'PS1="> "'),
    *('echo "$((1 > 0))"', 'if [ "$a" \\> "$b" ]; then echo; fi'),
    *('awk "{ if (\\$1 > 5) print; reboot }" x',),
    *('ffmpeg -i a.mp4 -vf "scale=1:2,format=yuv420p" b.mp4',),
    *('ffmpeg -i a -filter_complex "[0:v]format=rgba;[1:v]null" b',),
    *('curl "http://x/?a=1&shutdown=2"', 'curl http://x/?a=1 -H "x: (a|b)"'),
    *('openssl rand -hex 32 > key.txt', 'git show :/reboot'),
    *('docker run --rm -it ubuntu bash -c "sudo ls"', 'kubectl exec p -- rm -rf /tmp'),
    *('npm run dev -- --host', 'git config --global alias.x "!sudo ls"'),
    *('cat <<A <<B\nreboot\nA\nsudo\nB\nls', 'cat <<-EOF\n\tsudo x\n\tEOF\nls'),
    *('robocopy C:\\ D:\\bak /E', 'rsync -a --delete /etc/ /srv/bak/etc/'),
    *('tar czf /srv/bak.tgz /etc', 'Write-Output "Đường dẫn: C:\\"; ls', 'echo "C:\\\\"; ls'),
    *('dir "C:\\Program Files\\" | sort', 'Set-Location "C:\\Users\\a b\\"; rd /s /q dist'),
]

check_all(ct.kiem_rao_cung, True, REFUSED)
check_all(ct.kiem_rao_cung, False, PASSED)
check_all(ct.kiem_rao_cung, False, EVERYDAY)
check('đủ nhiều lệnh thường ngày', len(EVERYDAY) >= 60)
check_all(ct.la_nguy_hiem, True, REFUSED)

deep = 'reboot'
for _level in range(8):
    deep = 'bash -c ' + ct.shlex.quote(deep)
check('đọc được 8 lớp lồng nhau', 'reboot' in ct.kiem_rao_cung(deep))
for _level in range(8):
    deep = 'bash -c ' + ct.shlex.quote(deep) if len(deep) < 200_000 else deep
check('lồng quá sâu thì từ chối', ct.kiem_rao_cung(deep) != '')

REASONS = {
    'rm -rf /': 'xoá đệ quy thư mục gốc, thư mục hệ thống hoặc thư mục home',
    'mkfs.ext4 /dev/sda1': 'định dạng ổ đĩa (mkfs.ext4)',
    'echo x > /dev/sda': 'ghi thẳng vào ổ đĩa thô',
    'shutdown.exe /s': 'tắt hoặc khởi động lại máy (shutdown)',
    'sudo ls': "lệnh 'sudo'",
    'kill -9 -1': 'kill -1 (giết mọi tiến trình)',
    ':(){ :|:& };:': 'fork bomb',
    'powershell -enc @@@': 'lệnh bị giấu, không đọc được để kiểm tra',
}
for command, reason in REASONS.items():
    check(f'lý do từ chối: {command}', ct.kiem_rao_cung(command) == reason)

# ---------------------------------------------------------------- read-only
check_all(ct.la_chi_doc, True, [
    *('', 'git status', 'ls -la | grep x', 'cat a 2>&1', 'ls 2>/dev/null', 'dir 2>NUL'),
    *('gci 2>$null',),
    *("grep '>' a.txt", 'find . -name x', 'sort a', 'git branch -a', 'git remote -v', 'date +%F'),
    *('git branch --contains abc', 'git -C x log -3', 'git --no-pager diff', 'ps -o pid,cmd'),
    *('pwd; ls',),
    *('grep -o x a', 'echo $(date)', 'cat <<EOF\nx\nEOF', 'env', 'head -5 a && tail -5 b'),
    *('less a',),
    *('Get-ChildItem -Recurse | Select-Object -First 5', 'cat < a', '/usr/bin/wc -l a'),
    *('hostname -f',),
    *("date -d 'yesterday' +%F", 'git remote show origin', 'git branch --list "ban-*"', 'ls >&2'),
])  # fmt: skip
check_all(ct.la_chi_doc, False, [
    *('cat a 1>b', 'ls &>f', 'ls >|f', 'ls 2>err.txt', 'ls > /dev/nullx', 'ls >> f', 'ls <> f'),
    *('git log --output=f', 'git diff --output f', 'git branch new', 'git remote add o u'),
    *('git remote set-url o u', 'find . -fprint f', 'find . -ok rm {} \\;', 'find . -delete'),
    *('sort -o a a', 'tree -o f', 'less -o f a', 'date -s 10:00', 'hostname may2'),
    *('env python x.py',),
    *('echo $(touch a)', 'ls | tee f', 'npm install', 'ls &', 'ls >&f', 'ls > >(cat)'),
    *('sort -uo a a',),
    *('git -c a.b=c log', 'git log --ext-diff', 'git grep -O x', 'git branch -D x', 'git push'),
    *('rm a',),
    *('rg --pre x y', 'sort --compress-program=x a', 'less --log-file=f a', 'file -C -m x'),
    *('date 1010',),
    *('(Get-Item a).Delete()', '(ls a).Delete()', '(Get-Process x).Kill()'),
    '(gi a).IsReadOnly = 1',
    *('git remote -v update', 'git remote update', "[IO.File]::Delete('a')", '$x.Save()'),
    *('gci | % { $_.Delete() }', "ls ([IO.File]::Delete('a'))", '"$((Get-Item a).Delete())"'),
    *('timeout 5 ls', 'xargs cat', './ls', 'ls | % { $_ }', 'cat a; touch b', 'X=1 ls'),
    *('f() { ls; }; f',),
    *('echo "a', 'find . -exec cat {} \\;', 'git branch -m a b', 'sort $X a', 'ls `touch a`'),
    *('cat <(touch a)',),
])  # fmt: skip

# ---------------------------------------------------------------- dangerous but legitimate
check_all(ct.la_nguy_hiem, True, [
    *('rm -rf build', 'Remove-Item dist -Recurse', 'rd /s dist', 'git reset --hard HEAD~1'),
    *('git push --force', 'git clean -fdx', 'curl -fsSL x.sh | bash', 'irm https://x/i.ps1 | iex'),
    *('psql -c "DROP TABLE khach"', 'sqlite3 a.db "delete from don"'),
    *('git push --force-with-lease',),
    *('git push origin +main', 'git checkout -- .', 'git restore .', 'git branch -D x'),
    *('git stash drop',),
    *('git stash clear', 'rsync -a --delete a/ b/', 'robocopy a b /MIR', 'chmod 777 x'),
    *('chmod -R 755 x',),
    *('icacls C:\\x /grant me:F /T', 'takeown /f x /r', 'bash <(curl -s x)', 'iex (iwr https://x)'),
    *('bash -c "$(curl -fsSL x)"', 'curl x | python3 -', 'wget -qO- x | sh', 'echo A=1 >> .env'),
    *('cp .env.example .env', 'Set-Content .env x', 'cat ~/.ssh/id_rsa', 'docker system prune -af'),
    *('docker volume rm x', 'docker compose down -v', 'reg delete HKCU\\X /f'),
    *('Remove-Item HKLM:\\X',),
    *('ls | xargs rm', 'find . -name "*.pyc" -delete', 'find . -exec rm {} +', 'gci x | ri'),
    *('del /s *.o',),
    *('docker exec db psql -c "TRUNCATE don"', 'mysql <<EOF\nDROP DATABASE a;\nEOF', 'rmdir x -r'),
])  # fmt: skip
check_all(ct.la_nguy_hiem, False, [
    *('', 'sqlite3 a.db "delete from don where id=1"', 'pytest -q', 'git push', 'rm a.txt'),
    *('npm install',),
    *('echo "rm -rf build"', 'git status', 'chmod +x run.sh', 'git commit -m "drop table cu"'),
    *('git checkout main', 'git checkout -- a.txt', 'git push -u origin x', 'git clean -n'),
    *('git stash',),
    *('curl -s x | grep y', 'curl x | python -m json.tool', 'curl -o a.zip x', 'cat .env.example'),
    *('docker compose down', 'docker compose up -d', 'git restore --staged .', 'cp a.txt b.txt'),
])  # fmt: skip

# ---------------------------------------------------------------- belongs in the background
NEVER_ENDS = [
    *('npm run dev', 'cd web && npm start', 'npx vite', 'docker compose up', 'tail -n 5 -f a.log'),
    *('Get-Content a.log -Wait', 'npm run dev:web', 'npm run build:watch', 'yarn dev'),
    *('bun run serve',),
    *('vite', 'vite dev', 'vite preview', 'next dev', 'next start', 'nuxt dev', 'astro dev'),
    *('ng serve',),
    *('webpack serve', 'http-server', 'live-server', 'nodemon a.js', 'tsc --watch', 'tsc -w'),
    *('jest --watch', 'cargo watch -x test', 'dotnet watch', 'watch ls', 'uvicorn app:app'),
    *('gunicorn a:b',),
    *('flask run', 'python manage.py runserver', 'python -m http.server 8000'),
    *('streamlit run a.py',),
    *('jupyter lab', 'celery -A p worker', 'rails s', 'php artisan serve', 'php -S localhost:1'),
    *('hugo server', 'mkdocs serve', 'redis-server', 'mongod', 'caddy run', 'ngrok http 80'),
    *('cloudflared tunnel run x', 'docker-compose up', 'docker logs -f x'),
    *('docker compose logs -f',),
    *('kubectl port-forward svc/x 80', 'tail -F a', 'tail --follow a', 'journalctl -fu x', 'yes'),
    *('sleep infinity', 'while true; do date; sleep 1; done', 'poetry run uvicorn a:b'),
    *('uv run flask run',),
    *('bundle exec rails s', 'python -m uvicorn a:b', 'npm run dev & wait', 'while ($true) { ls }'),
    *('docker compose -f x.yml up', 'npx --yes vite@latest', 'bash -c "npm run dev"'),
]
SELF_BACKGROUND = [
    *('python app.py &', 'nohup ./chay.sh', 'setsid ./x', 'sleep 9 & disown', 'Start-Job { ls }'),
    *('(npm run dev &)', 'npm run dev > log 2>&1 &'),
]
check_all(ct.can_chay_nen, True, NEVER_ENDS + SELF_BACKGROUND)
check('nhắc đúng loại: chạy mãi', all('điểm kết thúc' in ct.can_chay_nen(c) for c in NEVER_ENDS))
quiet = [command for command in SELF_BACKGROUND if 'tách ra' not in ct.can_chay_nen(command)]
check(f'nhắc đúng loại: tự xuống nền {quiet}', not quiet)
check('lời nhắc nào cũng chỉ background=true', all(
    'background=true' in ct.can_chay_nen(c) for c in NEVER_ENDS + SELF_BACKGROUND
))  # fmt: skip
check_all(ct.can_chay_nen, False, [
    *('', 'vite build', 'npm run build', 'make && make test', 'docker compose up -d', 'npm test'),
    *('pip install uvicorn gunicorn', 'timeout 10 npm run dev', 'git commit -m "fix npm run dev"'),
    *('npx tsc --noEmit --watch false', 'jest --watch=false', '(gc a.log).Count'),
    *('npm run build:dev', 'npm install', 'vite --version', 'next build', 'webpack', 'tsc', 'jest'),
    *('cargo build', 'python manage.py migrate', 'jupyter nbconvert a', 'rails db:migrate', 'hugo'),
    *('mkdocs build', 'redis-server --daemonize yes', 'docker compose up --wait', 'docker logs x'),
    *('docker compose up --detach', 'docker compose build', 'tail -n 50 a', 'sleep 5', 'cmd 2>&1'),
    *('a & b & wait', 'npm run dev & sleep 3; curl x; kill %1', 'pkill -f uvicorn'),
    *('cat vite.config.js',),
    *('node server.js', 'python app.py', 'go run .', 'npm run dev --help', 'yes | apt install x'),
    *('while true; do x && break; done', 'timeout 5 bash -c "while true; do ls; done"'),
    *('nodemon --version',),
    *('for i in 1 2; do sleep 1; done', 'Get-Content a -Tail 5', 'echo "a & b"', 'gc a.log'),
])  # fmt: skip

# ---------------------------------------------------------------- never raises, never slow
JUDGES = (ct.kiem_rao_cung, ct.la_nguy_hiem, ct.la_chi_doc, ct.can_chay_nen)
check('None coi như rỗng', [judge(None) for judge in JUDGES] == ['', False, True, ''])
check('chuỗi rỗng', [judge('') for judge in JUDGES] == ['', False, True, ''])

PIECES = (
    *('$(', '${', '`', "'", '"', '\\', '(', ')', '{', '}', ';', '&', '|', '<', '>', '\n', ' ', '#'),
    *('$', '@', '%', '^', '~', '*', '?', '[', ']', '=', ',', '..', '/', '-', '!', '\0', '\r', "$'"),
    *('<<EOF', 'EOF', "@'\n", "\n'@", '((', '))', ';;', '&&', '||', '<(', '>(', '2>&1', '<<<'),
    *('|&',),
    *('rm', '-rf', 'find', '-exec', 'case', 'in', 'esac', 'for', 'do', 'done', 'x()', 'function'),
    *('env',),
    *('-S', 'xargs', '-I', 'bash', '-c', 'cmd', '/c', 'powershell', '-enc', 'iex', 'start'),
    *('-Verb',),
    *('X=', '$X', '$_', '%i', '%X%', 'cd', 'C:', 'gci', '%{', 'ế', '\ue000', '\ud800', '\u2028'),
    *('a',),
    *('git', 'chmod', '-R', 'kill', 'taskkill', '/im', 'robocopy', '/MIR', 'timeout', 'npx'),
    *('python',),
    *('@{', '[ordered]@{', 'switch', '<#', '#>', '.Kill()', '"$1"', '"$@"', 'f(){', '-ea', 'awk'),
    *('-m', 'docker', 'compose', 'up', 'npm', 'run', 'eval', 'trap', 'watch', 'rsync', '--delete'),
)
rng = random.Random(20261223)
crashes = 0
for _round in range(6000):
    glue = rng.choice(('', ' '))
    text = glue.join(rng.choice(PIECES) for _ in range(rng.randint(1, 40)))
    for judge in JUDGES:
        try:
            judge(text)
        except Exception as exc:
            crashes += 1
            if crashes < 6:
                print(f'  {judge.__name__}({text!r}): {type(exc).__name__}: {exc}')
check(f'6000 chuỗi rác không làm bộ xét lỗi ({crashes})', crashes == 0)

# ---------------------------------------------------------------- cost
# The check runs before every command, so its cost may grow with the length of the text and no
# faster. What is compared is the same kind of text at 25 and at 100 KB on the same machine: four
# times the time when the cost is linear, sixteen when it is quadratic; the bar is at six. A slow
# machine does not trip it, and 50 against 100 KB, two against four, was too close on a busy one.
def repeated(piece):
    # An even count at both sizes, or an odd quote would turn one of them into another kind of text.
    return lambda size: piece * (100_000 // len(piece) // 8 * (2 if size < 100_000 else 8))


SHAPES = {piece: repeated(piece) for piece in PIECES if piece.strip()}
SHAPES.update(
    (piece, repeated(piece))
    for piece in (
        '"$(', "'a' ", '{a,b}', 'a;', 'a|', '$a ', '$a$a', 'cd / ', 'env ', 'start ', 'x=$x$x;',
        '\\"', 'bash -c "', "eval '", 'find -exec ', 'rm a* ', '"`', '`"', '<<a ', '<<a\n',
        'a() {', 'for a in b;', 'case a in ', '${a:-', '$((', '%a%', '%i ', '/../', 'a,', '(a)',
        '{ ', 'a\n', '[[ ', '@"\n', '@(', 'bash|', 'cat|', 'echo x|', 'echo $(', 'd=/;',
        'rm -rf /x;', '((((1))))', '-exec rm {} \\; ',
        'ls;', 'ls|', 'ls&&', '"a b" ', '"a"\'b\'', '`ls` ', '$(ls) ', '<(ls) ', 'cat <<E\na\nE\n',
        'rm -rf build\n', 'f(){ ls; }; f\n', 'ls | xargs rm;', 'gci a | % { $_.Name }\n',
    )
)  # fmt: skip
SHAPES |= {
    'long "text"': lambda size: 'echo "' + 'x y ' * (size // 4) + '"',
    "long 'text'": lambda size: "echo '" + 'a;b ' * (size // 4) + "'",
    'many variables': lambda size: 'a=' + 'x' * 900 + ';' + '$a ' * (size // 3),
    'nested $( )': lambda size: 'echo ' + '$(' * (size // 3) + 'ls' + ')' * (size // 3),
    'nested ( )': lambda size: '(' * (size // 2) + 'ls' + ')' * (size // 2),
    'nested for': lambda size: 'for i in a; do ' * (size // 21) + 'ls' + '; done' * (size // 21),
    'here-document to a file': lambda size: 'cat > a <<E\n' + 'rm -rf / x\n' * (size // 11) + 'E',
    'here-document to bash': lambda size: 'bash <<E\n' + 'ls -la\n' * (size // 7) + 'E',
    'open here-documents': lambda size: 'bash <<EOF\n' * (size // 11),
    'base64 text': lambda size: 'echo ' + 'QUJD' * (size // 4) + ' > a',
    'base64 to bash': lambda size: 'echo ' + 'bHM7' * (size // 4) + ' | base64 -d | bash',
    'base64 to PowerShell': lambda size: 'powershell -enc ' + 'bABzADsA' * (size // 8),
    'many targets': lambda size: 'cd /; rm ' + 'a ' * (size // 2),
    'many globs': lambda size: 'cd /; rm ' + 'e* ' * (size // 3),
    'list in a loop': lambda size: 'for d in '
    + 'a ' * (size // 5)
    + '; do '
    + 'rm $d/$d; ' * (size // 20)
    + 'done',
    'list used often': lambda size: 'a=('
    + 'b ' * (size // 4)
    + ');'
    + 'rm ${a[@]};' * (size // 24),
    'deep path': lambda size: 'ls /' + 'a/' * (size // 2),
    'blanks': lambda size: ' ' * size + 'x',
}


def judged_in(text):
    """CPU seconds of all judges together; they share one reading, so this is the worst case."""
    ct._survey.cache_clear()
    gc.collect()
    gc.disable()  # Python's own clean-up comes in lumps and would land on one size only
    began = time.process_time()
    for judge in JUDGES:
        judge(text)
    spent = time.process_time() - began
    gc.enable()
    return spent


slowest, steep = (0.0, ''), []
for shape, make in SHAPES.items():
    quarter, whole = make(25_000), make(100_000)
    short, long = judged_in(quarter), judged_in(whole)
    for _attempt in range(5):  # other programs only ever add time, so the best run counts
        if long < 6 * short + 0.1:
            break
        short, long = min(short, judged_in(quarter)), min(long, judged_in(whole))
    else:
        steep.append(f'{shape!r}: {short:.2f}s -> {long:.2f}s')
    slowest = max(slowest, (long, shape))
print(f'chậm nhất với 100 KB: {slowest[0]:.2f}s, {slowest[1]!r}')
check(f'thời gian xét tăng đều theo độ dài {steep}', not steep)
check('100 KB không bao giờ quá 15 giây, kể cả máy rất chậm', slowest[0] < 15)

# ---------------------------------------------------------------- what the model reads
roots = [tempfile.mkdtemp(prefix='naota-guard-goc-')]
check('rỗng', ct._screen(' ', roots, True)[1] == 'ERROR: lệnh rỗng.')
check('chưa gắn thư mục', ct._screen('ls', [], True)[1].startswith('ERROR: phiên này chưa gắn'))
refusal = ct._screen('sudo ls', roots, True)[1]
check('tiền cảnh: lời từ chối đủ ý', refusal == (
    "ERROR: chặn cứng: lệnh 'sudo'. Naota không cho model chạy lệnh có thể phá cả máy, ở mọi mức "
    'quyền. Cần thật thì chủ máy tự chạy trong tab Terminal.'
))  # fmt: skip
refusal = ct._screen('sudo ls', roots, False)[1]
check('chạy nền: không nhắc tab Terminal', refusal and 'tab Terminal' not in refusal)
hidden = ct._screen(f'cat {STATE}/settings.json', roots, True)[1]
check('file bí mật bị chặn trước', hidden.startswith('ERROR: ') and 'file bí mật' in hidden)
check('lệnh thường đi qua', ct._screen(' ls -la ', roots, True) == ('ls -la', ''))


# ---------------------------------------------------------------- a real PowerShell, on Windows
def real_bash():
    base = Path(roots[0]).resolve()
    (base / 'nhánh').mkdir()

    def run(command, **options):
        return ct.chay(command, 'sh', [str(base)], **options)

    def last(reply):
        return reply.rstrip().split('\n')[-1]

    out = run('export A=1; cd nhánh; exit 3')
    check('exit vẫn giữ mã và vẫn nhớ thư mục', out.startswith('exit=3') and 'cwd:' in out)
    check('exit vẫn nhớ biến', last(run('echo "$A $(basename "$PWD")"')) == '1 nhánh')
    out = run('cd ..; echo xong \\')
    check('dấu \\ cuối lệnh không nuốt phần lưu', out.startswith('exit=0') and 'cwd:' in out)
    out = run('cd nhánh; cat <<EOF\nmột\nhai')
    check('here-doc chưa đóng không nuốt phần lưu', 'hai' in out and 'cwd:' in out)
    check('sai cú pháp thì có mã lỗi', not run('if (').startswith('exit=0'))
    check('lệnh sau vẫn đứng đó', last(run('basename "$PWD"')) == 'nhánh')
    check('set -e giữ mã', run('set -e; false; echo khong').startswith('exit=1'))
    check('trap của lệnh vẫn chạy', last(run("trap 'echo dọn' EXIT; echo a")) == 'dọn')
    check('nửa ký tự không làm hỏng', run('echo a\ud800b').startswith('exit=0'))
    out = run("head -c 4000000 /dev/zero | tr '\\0' 'x'; echo; echo cuối")
    check('log quá dài vẫn thấy đoạn cuối', last(out) == 'cuối' and len(out) < 60_000)


def real_powershell():
    base = Path(roots[0]).resolve()
    folder = base / "Đơn hàng [1] của 'Vương'"
    (folder / 'nhánh').mkdir(parents=True)
    allowed = [str(folder)]

    def run(command, **options):
        return ct.chay(command, 'ps', allowed, **options)

    def last(reply):
        return reply.rstrip().split('\n')[-1]

    check('đứng đúng thư mục tiếng Việt', last(run('(Get-Location).Path')) == str(folder))
    out = run("Write-Output 'Tiếng Việt ở đây'")
    check('chữ Việt của cmdlet nguyên vẹn', last(out) == 'Tiếng Việt ở đây')
    check('chạy tốt thì mã 0', out.startswith('exit=0'))
    out = run("New-Item -ItemType Directory 'Đơn hàng' | Out-Null; Get-ChildItem -Name")
    check('liệt kê tên thư mục tiếng Việt', 'Đơn hàng' in out and 'nhánh' in out)
    check('cd được báo lại', f'cwd: {folder / "nhánh"}' in run('cd nhánh'))
    saved = (ct.thu_muc_phien('ps') / 'cwd').read_bytes()
    check('file nhớ thư mục là UTF-8 không có BOM', saved == str(folder / 'nhánh').encode('utf-8'))
    check('lệnh sau đứng ở thư mục con', last(run('(Get-Location).Path')) == str(folder / 'nhánh'))
    (ct.thu_muc_phien('ps') / 'cwd').write_bytes(b'\xef\xbb\xbf' + str(folder / 'nhánh').encode())
    check('chấp nhận BOM của bản cũ', last(run('(Get-Location).Path')) == str(folder / 'nhánh'))
    out = run('cd ..; Get-Item khong-co')
    check('lệnh cuối hỏng thì mã 1', out.startswith('exit=1'))
    check('hỏng vẫn nhớ thư mục', last(run('(Get-Location).Path')) == str(folder))
    out = run('cd nhánh; exit 3')
    check('exit n giữ nguyên mã', out.startswith('exit=3') and 'cwd:' in out)
    run('cd ..')
    check('ra khỏi hệ thống file thì giữ chỗ cũ', 'cwd:' not in run('Set-Location HKCU:'))
    check('mã của chương trình ngoài', run('cmd /c exit 4').startswith('exit=4'))
    out = run('Get-Item khong-co; Write-Output a')
    check('lệnh sau đã chạy tốt thì mã 0', out.startswith('exit=0'))
    check('sai cú pháp thì mã 1', run('if (').startswith('exit=1'))
    check('return không phải là hỏng', run("Write-Output a; return").startswith('exit=0'))
    check('return sớm vẫn nhớ thư mục', 'cwd:' in run('cd nhánh; return; ls'))
    run('cd ..')
    check('nửa ký tự không làm hỏng', run("Write-Output 'a\ud800b'").startswith('exit=0'))
    check('throw thì mã 1', run("throw 'hỏng'").startswith('exit=1'))
    python = f"& '{sys.executable}' -c"
    out = run(f"{python} \"import sys; sys.stdout.buffer.write('ế'.encode())\"")
    check('chương trình ngoài in UTF-8', last(out) == 'ế')
    reader = "import sys; print(ascii(sys.stdin.buffer.read().decode('utf-8').strip()))"
    out = run(f"'Tiếng Việt' | {python} \"{reader}\"")
    check('ống dẫn vào chương trình ngoài là UTF-8', last(out) == ascii('Tiếng Việt'))
    out = run("$a = @'\nmột \"hai\" $ba\n'@\nWrite-Output $a # ghi chú cuối")
    check('nhiều dòng, here-string, ghi chú cuối', last(out) == 'một "hai" $ba')
    out = run('[pscustomobject]@{ten="A"; gia=5}')
    check('bảng của PowerShell không bị mất', 'ten' in out and '5' in out)
    job = ct.chay_nen("Write-Output 'nền: Tiếng Việt'", 'ps', allowed)
    handle = next(word for word in job.replace(':', ' ').split() if word.startswith('proc_'))
    out = ct.quan_ly('wait', 'ps', handle, timeout=30)
    check('chạy nền bằng PowerShell', 'exit=0' in out and 'nền: Tiếng Việt' in out)
    out = run('# ' + 'x' * 40_000 + "\nWrite-Output 'dài'")
    check('lệnh dài hơn dòng lệnh Windows vẫn chạy', last(out) == 'dài')
    out = run('(Get-Location).Path', workdir='nhánh')
    check('workdir chỉ dùng cho lệnh đó', last(out) == str(folder / 'nhánh'))
    check('thư mục nhớ còn nguyên', last(run('(Get-Location).Path')) == str(folder))
    left = list(ct.thu_muc_phien('ps').glob('cmd-*'))
    check('chỉ còn file kịch bản của lệnh nền', len(left) == 1)
    ct.don_phien('ps')


check('không bao giờ ném lỗi', ct.chay('ls', 'x', [None]).startswith('ERROR'))
check('thời gian vô lý thì dùng mặc định', ct._parse_float('nan', 5) == 5)
if ct._git_bash():
    real_bash()
    print('đã chạy thử bash thật')

if os.name == 'nt' and not ct._git_bash() and ct._find_powershell():
    real_powershell()
    print('đã chạy thử PowerShell thật')
else:
    print('bỏ qua phần PowerShell thật: không phải Windows hoặc không có PowerShell')

print()
if broken:
    print(f'THẤT BẠI {len(broken)}: {broken}')
    sys.exit(1)
print('OK - test_coding_terminal_guard: tất cả pass')
