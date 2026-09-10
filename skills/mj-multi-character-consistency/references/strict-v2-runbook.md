# strict v2：可反复执行的多人保真流程

## 输出是什么

默认是“MJ生成环境/身体 + 已批准视角原头部确定性合成”，不是一次性纯MJ全图重绘。身份保真依赖真实人物素材、适配构图、无损导出；不能同时承诺任意新角度、新表情、重新打光和原脸像素不变。若用户只接受纯MJ，则进入生成式逐图验收路线，不伪称本合同仍能保证。

输入人物可来自不同项目，不把宋风四人样例写进通用默认值。人数没有写死在脚本中；只承诺本次所有已登记人物的指定保护区域，拥挤/遮挡/脸过小仍需拒绝或重新构图，不擅自减少人数。

## 三个可执行阶段

下列路径需要替换成当前任务实际绝对路径；使用已有Python和Pillow，不默认安装新模型。

1. 准备 `request.json` 和 `layout.json`，逐人审核素材与遮罩，然后冻结画布：

```text
python -B -X utf8 scripts/build_locked_canvas.py /abs/layout.json /abs/new-canvas-dir
```

2. 在授权范围内把 `head-anchors.png` 作为MJ Editor画布、风格图单独Style；按实际版本核对并提交。保存正式Job和每张原始候选，命名 `candidate-0.jpeg` 等。四候选任务不能只保存最好的一张。v2.1支持原始 `.jpeg/.jpg/.png/.webp`，核对真实格式、完整不透明RGB、同画布尺寸，拒绝动画、伪扩展名和重复编号；不要改扩展名冒充转换。

3. 对整批无损回贴、重建来源并逐人复算，生成待审记录和对照图：

```text
python -B -X utf8 scripts/finish_batch.py --manifest /abs/new-canvas-dir/layout-manifest.json --raw-dir /abs/originals --job-id REAL_MJ_UUID --out-dir /abs/new-batch-review-dir
```

脚本默认要求4张，支持1至4张；只有平台该任务确实为该批量时才按真实数量指定 `--expected-count`，不能借此隐藏失败图。额外编号也会阻断，不能小写数量绕过。Draft 24张源图研究任务要另行全量归档，不在此批处理支持范围。每个输出目录必须是新路径，拒绝覆盖已有成果。

批处理先验证整批再写输出；中途失败保留 `batch-state.json` 的 `FAILED_NOT_DELIVERABLE`、已完成编号及原件哈希。修正输入后使用新输出目录重跑，不把已有部分PNG当成整批成功。比较图保持原画幅，不拉伸成人脸比例错误的展示图。

批处理把视觉项默认写成UNKNOWN。逐张查看 `root-comparison.jpg`、`raw-versus-composites.jpg` 和原尺寸PNG，补完复核记录，再运行：

```text
python -B -X utf8 scripts/review_gate.py --require-strict /abs/new-batch-review-dir/candidate-0-review.json
```

只有 `STRICT_REVIEW_RECORD_PASS` 才是严格记录通过。它仍依赖真实看图判断，不是人脸识别器或外部独立验收的替代。旧记录即使退出0也只会返回 `LEGACY_REVIEW_RECORD_PASS`；严格模式直接阻断旧记录。

## 来源绑定合同

`request.json`：`schema_version:2`、完整 `expected_ids`、`characters`。每个人的结构：

```json
{"id":"C01","root":{"path":"/abs/root.png","sha256":"64_HEX"},"view":{"path":"/abs/approved-view.png","sha256":"64_HEX","view_id":"F","approval_evidence":{"path":"/abs/approval.json","sha256":"64_HEX"}}}
```

批准证据必须真实可读，不能为通过检查伪造用户批准。视角可等于根图；若是确定性裁切/缩放，保留根图、裁切、alpha/缩放顺序和派生关系，不能将派生技术说明写成新身份批准。历史已批准视角中的例外仍保留。缺图、裁断发髻、低清脸不能靠填写PASS消除。

`layout.json`：`schema_version:2`、`request:{path,sha256}`、画布尺寸和所有人物几何。`source`必须对应请求中的该人view，`matte`为与crop同尺寸的L蒙版；`protected_boxes_crop`覆盖实际五官/规定饰物，不是象征性几个像素。脚本支持等比例缩放、非重叠头部；不镜像、变形或自动配准。

`required_scene_checks`冻结本镜额外硬要求，例如竹林、四人换位、拿指定道具。若只是身份子实验，提前明确研究范围；不能出图后删除失败要求来获得PASS。

## 严格记录多出来的字段

在原有视觉记录之上必须有 `schema_version:2`、`request:{path,sha256}`、`layout_manifest:{path,sha256}`、`output_kind:deterministic_composite`、`original_output`、`pixel_contract_path`。每人加 `mask_coverage` 和 `seam`，均需真实视觉PASS。

`verify_cast_contract.py`会重建画布，验证根图/视角/布局/候选/最终PNG来源关系，复算每个人完整声明核心与外部区域，不信任报告自称的统计。漏人、引用错人、错原候选、换了源图、画布不再可复现、最终不是PNG或被改像素都会阻断。

## 遮罩和角度的实际成本

- 发簪与散发边缘要放大检查；A5实测发现小块旧背景残留。主体脸像素相同不等于没有拼贴接缝。
- 遮罩缩小必须新版本，报告每人减少了哪些核心像素，证明脸和规定饰物仍被覆盖；不能悄悄把保护范围缩成几个点。
- 匹配素材缺失时，生成新视角只是待验候选。既有正面/侧面素材可索引复用，但需要真实多人画面验证，不从文件存在推断通用成功。
- 只有现成像素可以确定性保留；完美新姿态生成不是Skill代码能制造的模型能力。

## 实施测试和画面验证分开

2026-09-07 v2.1源码96项工具测试由主代理复跑通过（17.791秒），包括身份来源、错误输入、批量失败状态、4种原件格式和离线证据闭包。2/6人迁移前向测试采用合成夹具，不是2/6真人视觉效果；真实图实验与未通过项以 `evidence.md`、项目实验台账为准。

全身镜头先按头身比例预留足够高度，不能指望“show feet”文字自动改变冻结锚点的大小。缩小头部又会降低脸部可判读性；两项都要验收。旧背景、颈部和衣领一起被冻结容易产生色块，即使脸像素一致也不合格。需要修mask时版本化并重新检查完整脸、头发和规定饰物覆盖。

下颈羽化必须逐人检查下巴位置。B4实测同一个起点对C01-C03在颈部、对C04却进入下巴，被独立QA拦住；保留中心眼鼻唇不等于保留完整脸。发缘旧背景若在原MJ结果里也存在，单纯缩小回贴mask不会消除它。最新B4-v4仍有接缝FAIL/UNKNOWN，不能把该样例直接设成默认全图PASS。
