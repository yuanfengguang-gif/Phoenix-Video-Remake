# v2.1 可迁移交付

## 交付两个东西

- Skill目录：说明、通用脚本、模板、测试；安装在当前环境的 skills 目录，目录名、frontmatter name和调用名保持 `mj-multi-character-consistency`。
- 每个项目的案例包：实际角色来源、已批准视角、遮罩、冻结需求/布局、原始MJ候选及真实Job。案例与Skill分开，不把宋风四人变成其他项目的默认演员。

脚本无网络，不安装依赖，不调用MJ，不含账号或密钥。需要已有Python与Pillow；2026-09-07实测Windows、Python 3.13.3、Pillow 12.3.0。迁移测试是同一Windows上不同目录、合成来源路径离线，不声称跨操作系统或第二台实体电脑验证。

## 导出与目的地冷启动

```text
python -B -X utf8 scripts/export_case.py --layout /abs/layout.json --raw-dir /abs/raw --job-id REAL_MJ_UUID --out-dir /abs/new-case
python -B -X utf8 /abs/new-case/run_case.py --out-name run-v1
```

原始批量默认4张，支持1至4；所有文件必须已下载、格式真实、尺寸匹配。新目录禁止覆盖。

导出器只跟踪明确 `path + sha256` 引用，不扫描整个项目。请求与布局被转成包内相对路径并重新冻结；原证据JSON字节不改。批准证据中引用的原始正面图、原批准记录等通过有界JSON闭包一并复制，使用 `evidence-index.json` 查包内文件，不依赖历史绝对路径。

默认上限256文件、256MiB、12层引用，另有4096引用/16MiB单JSON/64层JSON结构限制；循环、缺源、错SHA、异常JSON、凭据文件、无哈希path字段阻断。该防护不是通用敏感内容识别器；打包前仍审查授权、个人信息和内容，不把 secrets 放进任何输入。

历史证据使用项目根相对路径时显式给 `--evidence-base /abs/project`。遗留path-only字段必须另备明确的技术哈希绑定，再给 `--evidence-bindings /abs/bindings.json`：

```json
{"bindings":[{"document_sha256":"ORIGINAL_EVIDENCE_SHA256","json_pointer":"/exact/field","original_reference_path":"masters/root.png","reference":{"path":"/abs/project/masters/root.png","sha256":"ACTUAL_FILE_SHA256"}}]}
```

它不能重定向到无关文件，不能制造用户批准。普通完整来源合同不需要这两个选项。非支持的复杂证据格式要明确补JSON合同，不默默漏依赖。

目的地运行先验全包哈希、重建画布及像素，再生成新PNG和全新UNKNOWN视觉记录。迁移后必须新建一次运行；旧结果中的绝对路径和旧PASS不自动转移。SHA只能证明与清单一致，不能证明清单来自可信发布者。

## 运行和验收命令

```text
python -B -X utf8 -m unittest discover -s scripts -p test_*.py
python -B -X utf8 scripts/review_gate.py --require-strict /abs/case/run-v1/review/candidate-0-review.json
```

`run_case.py`退出0只是技术重建成功；视觉UNKNOWN/FAIL时gate退出2是正常阻断，不是“图片已交付”。所有拟交付图均要看完整场景、每人原图/结果、遮罩、接缝，逐项如实填写。记录足够完整但判断虚假的PASS，程序无法识破。

MJ网页环节仍需登录的可用浏览器、明确授权、素材与人工/代理视觉判断。此Skill不是免登录API、自动人脸识别器或无人值守100%成品生产机。严格像素模式不支持未经批准的新角度、表情、核心重新打光或完全遮挡的脸。
