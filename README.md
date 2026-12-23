# 宝妈港湾视频剪辑 · bmgw-video

给 Codex 桌面端和命令行使用的独立技能。沿用宝妈来客的片头、片尾、人物和 Z2 配置。没有工作室页面、账号、数据库或回传服务。由 Codex 看素材、写讲稿和分镜，在本机调用 OpenFilm 剪辑。附带批量建项、改稿和断点续做。

## 把这句话发给 Codex

> 请从 https://github.com/liwenxiang666/bmgw-video-skill 安装 bmgw-video。下载完整仓库，先检查系统与安装脚本，再从根目录运行对应的 install.sh 或 install.ps1。请完成渲染自检，告诉我剪辑目录在哪。先不下载语音模型。

也可[下载 ZIP](https://github.com/liwenxiang666/bmgw-video-skill/archive/refs/heads/main.zip) 解压，在根目录打开终端。只复制 SKILL.md 会缺少渲染环境。安装到当前用户，勿以管理员身份运行。

| 首发目标 | 安装命令 |
|---|---|
| Windows 11 x64，PowerShell | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1` |
| Ubuntu 22.04 / 24.04 x64 | `bash install.sh` |
| macOS 14+，Apple 芯片原生终端 | `bash install.sh` |

安装前会检查系统。需要联网、curl 和支持 Chromium 的桌面系统，Ubuntu 建议安装 fonts-noto-cjk。脚本按平台校验 micromamba，安装 Python、Node、FFmpeg、Poppler、OpenFilm、Chromium 并试渲染。网络中断后可重跑。依赖默认在 ~/.bmgw-video，技能在 ~/.agents/skills/bmgw-video。确认安装成功后重新打开 Codex 会话，在用户主目录的「宝妈港湾视频剪辑」打开项目可优先匹配关键词。其他目录也可使用，未触发时显式写 `$bmgw-video`。

## 直接说需求

- “根据当前目录的操作录屏和手册做一条教学视频，手机竖屏，姓名和号码脱敏。”
- “用这组产品图和录屏做 30 秒功能宣传片，先给我看关键短样。”
- “继续做《添加门店》，修改第二步的提示，保留上一版。”
- “给两个素材子目录各做一条教程，分别导出。”

教学默认整稿一次合成、单轨、固定 80% 高度悬浮字幕和章节人物。首次使用 Z2 自动下载模型和对齐校验组件，依赖安装前另留至少 12 GB，CPU 推理较慢。明确保留原声且无旁白时跳过。产品宣传默认无旁白，先以真实画面验证卖点，确认 10–12 秒短样后制作全片，单条主配乐，减少重复移动音效。缺关键证据会登记缺口。

输出在当前工作目录下的 **视频作品/片名/V1/**，包括 MP4、封面、可编辑工程、复核和验收记录。请保留整个作品目录便于改稿。多条作品各自独立，改稿递增版本。脚本在本机处理素材，模型准备好后可离线渲染和配音。Codex 本身的联网与数据处理由使用者的客户端和组织设置决定。只使用可信的本地工程。可选检索只用通用词。

## 验证与维护

候选版。已用 Linux 现有运行环境和合成素材做过渲染及 Z2 测试。各系统安装情况请查看 [Actions](https://github.com/liwenxiang666/bmgw-video-skill/actions)，Windows Server 跑通也不能替代 Windows 11 实机测试。完整语音下载测试需手动触发 workflow_dispatch。未验证的平台请先试短片。

- [技能入口及命令](skills/bmgw-video/SKILL.md) · [教学规范](skills/bmgw-video/scripts/tools/video/teaching/README.md) · [宣传规范](skills/bmgw-video/scripts/tools/video/promo/README.md)
- 用安装的 Python 加 -X utf8 运行 scripts/video.py doctor 可重做自检。维护者运行 `python tests/compare.py 工作室根目录` 比对模板和上游基线，差异须单独审核并复测。不会自动写回工作室。
- 升级用新包重跑安装脚本。卸载可移除用户技能和专用运行目录，保留自己的剪辑目录和作品。

代码按 [MIT](LICENSE) 发布。任何人可安装，宝妈来客标识、动画、声标和人物仅用于获授权的品牌内容，见[品牌条款](BRAND-LICENSE.md)及[第三方说明](THIRD-PARTY-NOTICES.md)。不含历史成片、客户素材或业务手册。
