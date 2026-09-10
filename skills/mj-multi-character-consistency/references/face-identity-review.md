# 人脸身份研究记录

保留已有MJ画风是硬条件：执行 [mj-style-preservation.md](mj-style-preservation.md)，身份和风格必须同时通过；Nano整图不得直接替换底图。
独立保存face-review.json，包含真实任务ID/完成状态、输入输出路径与SHA、原母图和批准视角依据、目标人物ID及位置、实验变化、对照图路径、复核者与是否独立QA。这是视觉记录规范，不是现有review_gate.py输入，也没有自动识别人脸的能力。

逐人记identity为PASS/FAIL/UNKNOWN，说明脸形、眼鼻唇关系、年龄感、发际线及混人证据。正常角度/表情/光照变化不必然换人；脸过小、模糊、遮挡、裁断或证据不足时UNKNOWN。

分别记录：

- identity_result：所有目标人物身份PASS且人数/映射正确才PASS；有FAIL则FAIL，其余UNKNOWN。
- requested_change：角度、姿态、景别或机位是否实际发生，PASS/FAIL/UNKNOWN；没有要求变化时NOT_APPLICABLE。
- blend_naturalness：头身角度、颈部接合、光线、边缘，PASS/FAIL/UNKNOWN。

只有identity_result和requested_change均PASS才记本组身份变化测试通过。融合问题另述，不能将身份测试通过称为完整画面可交付。道具、服装、发饰默认NOT_IN_SCOPE，不是身份的否决项；用户另行明确要求完整成品时再加相应检查。

保留每张结果与分母，UNKNOWN不计通过。不得用未校准的相似度阈值、衣服颜色或像素差冒充人脸判定。旧整镜失败报告保持历史原义，不回写为新口径成功。

局部修一人时，人工记录必须包含所有人物，尤其是目标新脸；local_semantic_finish的faces及自动模板只对应受保护的人，不是完整身份验收。区外RGB精确保留可以PASS，但目标新脸身份仍可能FAIL/UNKNOWN。

另行记录用户采用与根图晋级及依据。G14较早RESULTS的“未用户采用”已被最终HANDOFF中明确认可本镜覆盖；G16没有因此被采用，根图均未晋级。每个case列首次结果、修复次数、失败类型、风格和接缝；独立QA未执行写NOT_RUN。参考field-lessons.md的G14—G20状态表。
