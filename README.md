# Phoenix-Video-Remake / 凤凰视频复刻

一个面向 Codex 的参考视频逆向工程与 AI 视频复刻编排 Skill。它从本地或经授权下载的参考视频中提炼镜头语法、节奏、运镜、光线、表演、声音与剪辑规律，生成新的、来源中立的复刻方案。

默认生成模型为 MiniMax H3；Seedance 2.5 和 Seedance 2.0 作为需要明确确认的备选。真实上传、付费生成、重试和发布均设置独立授权闸门。

## 主要能力

- 确定性媒体取证与逐镜时间轴
- 来源特定人物、品牌、台词、剧情和音乐的中立化
- 可复用制作 Profile 与多模态素材职责表
- 分镜级起始画面、动作、摄影机、结束画面和衔接提示词
- MiniMax H3 主路由与 Seedance 备选路由
- 人物、服装、产品、肢体、背景、物理关系和音画连续性 QC
- 分析、提示词、提交、生成、QC与发布状态的严格分离

Skill入口位于 [`skills/phoenix-video-remake/SKILL.md`](skills/phoenix-video-remake/SKILL.md)。

## MJ 多人物人脸一致性 Skill

另附独立入口 [`mj-multi-character-consistency`](skills/mj-multi-character-consistency/SKILL.md)，用于保留 Midjourney 画风、按需用 Nano Banana Pro 修复指定人物，并通过本地局部合成保护其他人脸。包含 Python/Pillow 工具、模板、离线测试及实测经验；无需运行视频流程。

当前证据限于有限样本：G14本镜获用户认可，G16一种转向通过主代理初审；姿势、新机位及专门混合机制仍未完整验证，不能保证任意人物或角度一次成功。完整经验和失败边界见[实测总结](skills/mj-multi-character-consistency/references/field-lessons.md)。仓库不附实验原始媒体或身份批准包，摘要不代替独立视觉QA。

可单独安装：

```powershell
npx skills add yuanfengguang-gif/Phoenix-Video-Remake --skill mj-multi-character-consistency
```

工具要求 Python 3.10+ 和 Pillow，默认本地预检；真实上传/生成按当前授权执行，API配置不写入仓库。模型与协议属于历史已测配置，调用前需重新核验。

## 上游与运行条件

本项目以 `chiphoton/MiniMax-H3-Codex-Drama` 的专业 H3 Skills 为主要上游，并编排 `video-download`、`video-understand`、FFmpeg、Whisper以及可选的火山方舟执行路径。上游项目不会被静默安装或执行；请根据Skill的环境诊断和授权闸门配置所需组件。

## 安装

```powershell
npx skills add yuanfengguang-gif/Phoenix-Video-Remake --skill phoenix-video-remake
```

安装MiniMax H3上游Skills：

```powershell
npx skills add chiphoton/MiniMax-H3-Codex-Drama --all -g -a codex -y
```

安装本地下载与转录依赖：

```powershell
python -m pip install -r requirements.txt
```

安装依赖后新建Codex任务，使技能列表重新加载。云端生成还需要用户自行配置官方MiniMax或火山方舟API凭证；仓库不接收、保存或提交密钥。

## 环境诊断

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File skills/phoenix-video-remake/scripts/diagnose_environment.ps1
```

诊断脚本只报告工具、显卡、磁盘、ComfyUI端口和凭证是否存在，不输出凭证内容，也不下载或生成媒体。

## 许可证

本项目以MIT许可证发布。MiniMax H3模型权重、平台API、参考素材及第三方依赖仍分别适用其自身许可证和服务条款。
