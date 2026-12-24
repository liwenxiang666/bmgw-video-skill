# 宝妈港湾视频剪辑 · bmgw-video

给 Codex 桌面端和命令行使用的独立技能。沿用宝妈来客的片头、片尾、人物和 Z2 配置。没有工作室页面、账号、数据库或回传服务。由 Codex 看素材、写讲稿和分镜，在本机调用 OpenFilm 剪辑。附带批量建项、改稿和断点续做。

## 把这句话发给 Codex

> 请从 https://github.com/liwenxiang666/bmgw-video-skill 安装 bmgw-video。下载完整仓库，先检查系统与安装脚本，再从用户当前工作目录用绝对路径运行对应的 install.sh 或 install.ps1。请完成渲染自检，告诉我剪辑目录在哪。先不下载语音模型。

也可[下载 ZIP](https://github.com/liwenxiang666/bmgw-video-skill/archive/refs/heads/main.zip) 解压，在根目录打开终端。只复制 SKILL.md 会缺少渲染环境。安装到当前用户，勿以管理员身份运行。

| 首发目标 | 安装命令 |
|---|---|
| Windows 11 x64，PowerShell | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1` |
| Ubuntu 22.04 / 24.04 或 Deepin 25 x64 | `bash install.sh` |
| macOS 14+，Apple 芯片原生终端 | `bash install.sh` |

安装前会检查系统。需要联网、curl 和支持 Chromium 的桌面系统，Linux 建议安装 fonts-noto-cjk。脚本按平台校验 micromamba，安装 Python、Node、FFmpeg、Poppler、OpenFilm、Chromium 并试渲染。网络中断后可重跑。依赖默认在 ~/.bmgw-video，技能在 ~/.agents/skills/bmgw-video。确认安装成功后重新打开 Codex 会话，在用户主目录的「宝妈港湾视频剪辑」打开项目可优先匹配关键词。其他目录也可使用，未触发时显式写 `$bmgw-video`。

请 Codex 直接安装，无需用户操作终端。使用完整仓库，从用户当前可写工作目录以绝对路径调用安装脚本。全局只读时自动安装到当前目录的「宝妈港湾视频剪辑」（Windows 为 BMGW-Video），直接读取该目录 AGENTS.md 指向的技能，验证 doctor。告知用户打开该目录即可自然语言使用。不要将临时源码目录用作安装工作目录。局部安装只在这个目录及子目录生效。

## 直接说需求

- “根据当前目录的操作录屏和手册做一条教学视频，手机竖屏，姓名和号码脱敏。”
- “用这组产品图和录屏做 30 秒功能宣传片，先给我看关键短样。”
- “继续做《添加门店》，修改第二步的提示，保留上一版。”
- “给两个素材子目录各做一条教程，分别导出。”

教学默认整稿一次合成、单轨、固定 80% 高度悬浮字幕和章节人物。首次使用 Z2 自动下载模型和对齐校验组件，依赖安装前另留至少 12 GB，CPU 推理较慢。明确保留原声且无旁白时跳过。产品宣传默认无旁白，先以真实画面验证卖点，确认 10–12 秒短样后制作全片，单条主配乐，减少重复移动音效。缺关键证据会登记缺口。

输出在当前工作目录下的 **视频作品/片名/V1/**，包括 MP4、封面、可编辑工程、复核和验收记录。请保留整个作品目录便于改稿。多条作品各自独立，改稿递增版本。脚本在本机处理素材，模型准备好后可离线渲染和配音。Codex 本身的联网与数据处理由使用者的客户端和组织设置决定。只使用可信的本地工程。可选检索只用通用词。

## 续改与换机

从 0.1.0-rc.4 起，带 Z2 旁白的作品把整稿干声和校验记录放在片名目录下的 `旁白凭据` 中。请保护好这些本地文件。给观众只需发送 MP4。

1. 旧版已交付的工程在原电脑升级后，先运行 `video.py portable 作品目录` 补齐当前版本的凭据。原干声或凭据已经丢失时需恢复备份。此命令不改历史成片。
2. 整个片名目录原样复制到新电脑，包含素材、各版本、旁白凭据和宣传短样。安装技能后用 `video.py verify 作品目录` 检查，再执行 `revise`。沿用已验证的 WAV 无需重新合成。要换稿时新电脑仍须准备本地模型。
3. `resume` 和 `verify` 会检查最新交付的 MP4、工程、封面、复核和验收记录。旧版未保存封面与复核记录的校验值，只能检查可用性。缺失时先从备份恢复，`show` 仍可查看元数据。

运行 `video.py --help` 查看命令，`--version` 查看版本。成功输出兼容原 JSON。失败时标准错误最后一行包含 `error.code` 和 `error.message`。退出码 2 表示用法或输入错误，3 表示文件缺失或交付不完整，4 表示占用或读写失败，5 表示外部工具失败，1 表示未分类异常。

## 验证与维护

候选版。已用 Linux 现有运行环境和合成素材做过渲染及 Z2 测试。各系统安装情况请查看 [Actions](https://github.com/liwenxiang666/bmgw-video-skill/actions)，Windows Server 跑通也不能替代 Windows 11 实机测试。普通推送运行合成素材回归。版本标签和手动触发会额外下载语音依赖并测试整稿合成与迁移。手动运行默认只测试。维护者在 main 上填写与代码一致的候选标签（如 `v0.1.0-rc.4`）时，四个环境全部通过后才打包并发布 GitHub 预发行版。未验证的平台请先试短片。

- [技能入口及命令](skills/bmgw-video/SKILL.md) · [教学规范](skills/bmgw-video/scripts/tools/video/teaching/README.md) · [宣传规范](skills/bmgw-video/scripts/tools/video/promo/README.md)
- 用安装的 Python 加 -X utf8 运行 scripts/video.py doctor 可重做自检。维护者运行 `python tests/compare.py 工作室根目录` 比对模板和上游基线，差异须单独审核并复测。不会自动写回工作室。
- 升级用新包重跑安装脚本。卸载可移除用户技能和专用运行目录，保留自己的剪辑目录和作品。

代码按 [MIT](LICENSE) 发布。任何人可安装，宝妈来客标识、动画、声标和人物仅用于获授权的品牌内容，见[品牌条款](BRAND-LICENSE.md)及[第三方说明](THIRD-PARTY-NOTICES.md)。不含历史成片、客户素材或业务手册。

## 本机加速与试听

新版会自动识别硬件。首次需要新合成 Z2 时，先准备 CPU 环境。Windows 和 Linux 在驱动与设备初筛通过时尝试独立的 CUDA、XPU 或 ROCm 环境，额外需预留至少 16 GiB 空间。Apple 芯片使用原生 PyTorch 的 MPS。不会安装或修改系统驱动。空间不足、下载失败或 GPU 无法执行时继续用 CPU。网络恢复后可手动重测。

使用安装环境的 Python 加 `-X utf8` 运行技能目录下的 `scripts/video.py`，也可以直接让 Codex 执行。

| 命令 | 用途 |
|---|---|
| `doctor` | 检查安装，试渲染并查看实际编码器 |
| `accel-info` | 查询硬件、校准记录及推理进度 |
| `accel-calibrate` | 重新实测，必要时重试依赖安装 |
| `accel-confirm TOKEN` | 用户听完同稿两版并认可后启用候选 |
| `accel-reset` | 恢复并锁定 CPU 原版，手动校准可重新开启 |
| `accel-batch 讲稿数组.json` | 多条完整讲稿复用一次模型加载，仍逐条配音验收 |

原版为 CPU 10 线程。保持 FP32、角色、种子和合成参数。GPU 需通过实际运行检测且可用显存预算至少 10 GiB。首次校准额外耗时可能较长，建议空闲时运行。比较同稿推理耗时、内容、对齐、音高、频谱和停顿，至少节省 10% 推理时间且质检通过才提供候选。试听前继续按原版制作。更换硬件或关键推理环境后重新校准。短稿表现不代表整片速度。硬件编码另做同源帧数和 SSIM 对比，未通过继续软件编码。可用 STUDIO_FILM_WORKERS=1 至 8 手动调节并发，默认自动选择。
