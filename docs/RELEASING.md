# Публикация и релиз / Publishing and releases

*English summary:* run the privacy check below, build the kernel once per kernel version (section 2), run `.\build.ps1`
(zip + `setup.exe`), push the repository (no `dist/`, no `assets/wsl-kernel/`), attach the installer, the zip and the kernel
source archive to a GitHub Release.

## 1. Перед публикацией: личные данные

В репозиторий не должны попасть адреса ваших устройств, ключи, логи, пути профиля.

```powershell
# адрес ваших AirPods в любом виде (подставьте свой, 12 hex-цифр) — должно быть пусто
git grep -n -i -E "<AABBCCDDEEFF>|<AA:BB:CC:DD:EE:FF>"
# имя пользователя / почта / путь профиля — должно быть пусто
git grep -n -i -E "C:\\\\Users\\\\|@gmail|LinkKey"
# что реально уйдёт в репозиторий: без dist/, bin/, obj/, assets/wsl-kernel/
git status --short
git ls-files | Select-String "dist/|/bin/|/obj/|wsl-kernel|\.vhdx|bzImage"
```

В тестах и примерах используется выдуманный адрес `A1:B2:C3:D4:E5:F6`. Скриншоты в `docs/` проверены: на
`driverless-setup.png` адрес заменён на `AA:BB:CC:DD:EE:FF`. Новые скриншоты окна настройки мастера показывают реальный адрес —
маскируйте его перед коммитом.

## 2. Ядро WSL: собирается один раз мейнтейнером, прошивки внутри нет

С версии 0.2 ядро AirPods Control **не содержит прошивку MediaTek** (`CONFIG_EXTRA_FIRMWARE` пуст, `build.ps1` проверяет это
и иначе отказывается собирать релиз). Прошивку на ПК пользователя скачивает пакет Alpine `linux-firmware-mediatek`, а мост
передаёт её ядру через sysfs (`bridge/linux/fwload.py`). Ограничение лицензии ([kernel/LICENCE.mediatek](../kernel/LICENCE.mediatek):
«not as part of the Linux kernel») поэтому к релизу не относится: прошивку мы не распространяем вовсе. Это не юридическая консультация.

Сборка (≈30–40 мин, 12 потоков), в одноразовом Alpine-дистрибутиве WSL от root:

```sh
SRC_OUT=/kb/src sh kernel/build-kernel.sh /kb/out
```

* `/kb/out/*` → `assets\wsl-kernel\` (в git не попадает): `bzImage`, `modules.vhdx`, `config`, `BUILDINFO`, `SHA256SUMS`;
* `/kb/src/<tag>-airpodscontrol-src.tar.gz` → `dist-kernel-src\` — точные исходники (тег Microsoft + наши патчи),
  требование GPL-2.0. Прикладывается к релизу как отдельный файл.

Пересобирать нужно только при смене тега ядра или патчей.

## 3. Сборка

```powershell
.\build.ps1
```

Результат — `dist\AirPodsControl-<версия>-setup.exe` (основной файл для пользователей) и `dist\AirPodsControl-<версия>-win-x64-portable.zip`.
Inno Setup 6 берётся из стандартных мест или из `.tools\innosetup` (портативная распаковка официального установщика с ключом `/PORTABLE=1`). Версия задаётся в
`Directory.Build.props`. Exe не подписан: SmartScreen будет предупреждать, пока у проекта нет подписи кода.

## 4. GitHub

```powershell
git add -A
git commit -m "Driverless mode (WSL2 bridge), press-and-hold modes, bilingual README"
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```

Файлы больше 100 МБ GitHub в репозиторий не принимает: ядро (`modules.vhdx` ≈252 МБ) и архивы — только в Releases
(лимит 2 ГБ на файл). `.gitignore` уже исключает `dist/`, `bin/`, `obj/` и `assets/wsl-kernel/`.

Релиз: тег `v<версия>`, приложить `setup.exe`, zip и `dist-kernel-src\<tag>-airpodscontrol-src.tar.gz`. Шаблон описания:

```
AirPods Control v0.2.0 — install and use: download setup.exe, run it, done. Nothing to compile.

- One installer (per user, no admin rights). The MediaTek WSL kernel is included (without firmware inside: the setup
  downloads Alpine's linux-firmware-mediatek package and the bridge hands the firmware to the kernel).
- The setup wizard offers to install WSL2 if it is missing, and installs usbipd-win even without winget.
- Driverless mode: listening modes and exact battery through a WSL2 bridge (Bluetooth pauses ~12–15 s per command).
- No Windows Test Mode, no Secure Boot change, no driver. MIT licence.
- Kernel source (GPL-2.0): <tag>-airpodscontrol-src.tar.gz attached below.
- Known issue: the WSL VM uses about 900 MB of RAM while the bridge is active (`wsl --shutdown` frees it).
- Not code-signed (SmartScreen warning).

Скачайте setup.exe, установите и пользуйтесь: ничего собирать не нужно. Ядро WSL для MediaTek уже внутри (без прошивки:
мастер скачивает пакет прошивки Alpine). Мастер сам предложит установить WSL2. Без тестового режима Windows и без
отключения Secure Boot. Известная проблема: пока мост активен, ВМ WSL занимает около 900 МБ ОЗУ.
```
