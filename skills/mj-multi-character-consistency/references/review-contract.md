# 结果验收记录

新严格交付以 [strict-v2-runbook.md](strict-v2-runbook.md) 的schema_version 2为准。下列字段亦适用于历史研究记录；旧记录通过只返回LEGACY_REVIEW_RECORD_PASS，不是严格通过。

每张候选建立一个JSON记录。路径相对于记录所在目录；文件必须已落地。参考图和结果变更会使旧校验失效。

必需字段：

- `job_id`：平台真实UUID，不接受optimistic占位。
- `job_status`：`COMPLETED`才能进入交付记录完整性检查。
- `scope`：本次场景/变化范围的清楚描述，不能写任意场景通用保证。
- `output`：`path`、`sha256`。
- `reference_files`：以角色ID为键的对象，例如 `{"C01":{"path":"master.png","sha256":"..."}}`；不是数组。
- `expected_ids`：所有应出现的角色，唯一且非空。
- `observed_count`、`mapping_status`：人数与身份位置映射。
- `characters`：每人`id`、`identity`、`hair`、`age`、`wardrobe`、`props`，均为`PASS / FAIL / UNKNOWN`；`notes`须写可见证据，不能只有分数。
- `anatomy_status`、`style_status`：全图手身关系、目标画风。
- `reviewer`、`review_method`、`evidence_path`：复核者、方法（如visual）、并排参考或详细复核报告。
- 镜头有额外硬要求时必须列 `additional_requirements`，例如 `{"background_change":"UNKNOWN"}`；非PASS会阻断。背景变化失败不能藏在备注中，同时把风格通过当作环境通过。

执行：

```text
python -X utf8 scripts/review_gate.py --require-strict /absolute/path/candidate-review.json
```

严格模式退出0表示来源与逐人像素重算通过、记录完整且所有人工复核项为PASS，输出`STRICT_REVIEW_RECORD_PASS`。它不验证人工判断正确性。退出2为`REVIEW_RECORD_BLOCKED`。脚本无网络、无生成能力、不修改资产。

不要使用人脸RGB像素差、衣服颜色、CLIP整体相似度或未经本项目正负样本标定的阈值替代逐人身份验收。量化模型如被引入，应说明模型适用性、脸部质量、阈值校准及误判风险。

## 确定性合成的附加记录

合成结果仍引用其真实上游MJ `job_id`，另外标记 `output_kind: deterministic_composite`、`source_job_id`、原始候选路径/哈希和像素合同报告，不伪造新Job。`output.path`必须指合成PNG，不把原候选QA直接套给合成结果。

对应字段为 `original_output: {path,sha256}` 和 `pixel_contract_path`。门禁核对原始文件、来源Job、合同状态/输出哈希、非空核心和精确标记；仍不执行人脸识别或自动判断遮罩语义覆盖。

`restore_locked_regions.py`输出 `PIXEL_CONTRACT_PASS` 只证明声明保护区域的解码RGB；其视觉/道具字段故意保持NOT_RUN。另建视觉复核记录，不覆盖底层报告的运行事实。缩小遮罩必须版本化并披露保护范围变化；小块像素相同不能证明整张脸被覆盖。制作逐人mask叠加和根图对照，确保五官与规定发饰未被漏掉。
