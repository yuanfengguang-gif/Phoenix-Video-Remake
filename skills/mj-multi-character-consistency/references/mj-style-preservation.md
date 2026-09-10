# MJ 画风保持合同

生成前冻结：原MJ路径/SHA、工作画布及变换、目标角色、允许区域alpha及SHA、其他脸的保护区域。身份依据与风格依据分开：人物参考用于身份，MJ底图用于视觉风格。先看完整图和alpha，不让许可区域误碰其他脸。

生成后先验几何：输出尺寸、镜头、头中心/尺度、遮挡和构图是否相容。相同分辨率不代表坐标相同。失配时拒绝合成；不把全图变形、强行贴脸或重画mask包装成通过。

合成只允许冻结alpha内变化，向内羽化且边界降为0。输出无损PNG，并用解码像素检查所有alpha=0像素与冻结底图完全相同，逐人保护区也分别检查。精确保留来自本地合成，不是Nano硬mask能力。

另看许可区域内的暖冷关系、亮度/对比、打光方向、柔光、肤质、细节锐度、景深、颈部与边缘。全图与原生脸部裁切都需对照；不以自动颜色相似度代替视觉验收。禁止为了掩盖面部偏色而整体调色MJ背景。任何局部调色另留原件、记录变换并重验。

face-review.json 增加 style_preservation 对象，记录 baseline、working_transform、alpha、geometry_compatible、outside_pixels_exact、face_style、seams、result、reviewer。状态用PASS/FAIL/UNKNOWN；未执行用NOT_RUN。所有必要项PASS才可标style_preservation.result=PASS。identity_result和style_preservation.result必须都PASS才可交付为“保留MJ风格的人脸一致性图”，任一UNKNOWN不得用整体观感掩盖。目标角度/姿势/镜头变化仍独立验收。

G6四人五图编辑出现身份疑似串位、构图重排与画风变化，已作为失败证据。后续G14逐人局部修复及G16有限转头已有主代理身份/风格/接缝初审通过，G14本镜获用户认可；仍非任意角度保证或独立QA。道具不作为身份研究阻塞项。

G14局部低频光色匹配与轻度柔化是一个有记录的成功样本；其48px/0.7px参数取决于本案尺寸，不是通用默认。保留原始Nano图、未经匹配变体及变换记录，仅在冻结alpha内合入，重验五官、肤质与接缝。G18/G19四脸及区外像素精确保持，但肩袖接缝失败，说明像素合同通过不等于风格/融合通过。详见field-lessons.md。
