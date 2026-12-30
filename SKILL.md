---
name: pink-weather-diptych
description: 将用户上传的 1 张照片（手持饮品、甜点、玩偶、人像或日常静物）离线渲染为 3:4 竖版「粉色天气双拼」动态短视频（720×960、30fps、3.00 秒 H.264 MP4）。上半幅为淡紫粉径向渐变天空、闪烁白星尘、与下半幅保持 1:1 原比例的云朵与断瓣星形照片窗及断网天气提示；下半幅为等比满幅原照、轻手持微晃与三处打字机短词；19 颗四/五角落星自上而下穿过中线时由深紫瞬时翻转为柔光浅粉。适用于单图转浪漫治愈双拼短视频，不用于多图拼贴或静图修图。
license: "MIT"
---

# 粉色天气双拼 · Pink Weather Diptych

**看图定焦点与文案 → 投放原图与完整 Skill 包 → 执行包内唯一固定脚本 → 私下验收 6 帧质检图 → 仅发布唯一最终 `.mp4`。**

本 Skill 完全离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），将任意单张照片渲染为 720×960、30fps、3.00 秒的高清 H.264 `yuv420p` MP4 短视频（默认无声，支持传入本地授权 `bgm` 音频，不添加程序合成音效）。

---

## 执行流程

1. **确认素材与画面意图**：
   - 需要用户提供 1 张照片（JPG/PNG/WebP）。若缺少照片，请用户上传后再执行；仅安装 Skill 时不运行渲染。
   - 观察照片主体（饮品、甜点、人物面部或核心道具）位置，确定封面构图焦点 `focus: [fx, fy]`（默认 `[0.5, 0.5]`，主体偏下时可设为 `[0.5, 0.58]`），使主体自然落在下半幅中央并同步居中于上半幅云窗中。
   - **看图定制下半幅 3 处氛围感打字机短词（必做，严禁照搬示例词或呆板贴标签）**：
     - 必须始终在 `captions`（3 组短词，每组 1～3 词或 2～6 字）中**围绕照片的时间感、光影与松弛情绪拟词**（例如午后饮品/静物 `["slow noon", "soft pink", "warm haze"]`、暖阳宠物/日常 `["sunbeam", "quiet hours", "warm drift"]`、温柔人像 `["daydream", "soft light", "rose mist"]`）；若用户明确给了文案则原样采用，**严禁照搬 `milk tea`，也严禁写直白口语标签**；
     - 上半幅云内 4 行模拟断网天气提示属于该玩法的标志性 UI 视觉母题，通常保留经典天气断网提示（用户要求改写或中文化时同步传入 `weather_lines`）。
   - 详细字段与默认值见[参数与字段说明](references/params.md)。

2. **投放素材与完整 Skill 包**：
   - 通过宿主文件投放能力，将用户照片与本 Skill 完整目录（含 `scripts/render.py` 与 `assets/fonts/`）投放到沙箱工作区，取得真实相对工作区路径。
   - 严禁将素材代号、远端 URL、外部绝对路径或 `..` 跨目录路径直接传入脚本。

3. **执行唯一固定渲染命令**：
   - 在工作区根目录（工作目录 `.`）执行唯一固定命令，仅替换相对路径与 JSON 参数：

```text
python3 '<包相对路径>/scripts/render.py' --out '<工作区内本次输出目录>' --config-json '<本次任务的 JSON 对象>'
```

   - **单引号转义规则**：Bash 外层使用单引号包裹路径和 JSON，JSON 内部统一使用双引号；若文案含英文撇号 `'`（如 `isn't`），在 Shell 层必须转义为 `'\''`（严禁写成 `\'`）。
   - **硬性执行边界**：
     - 严禁端内现场编写或修改 Python/Shell/HTML 代码、另写临时 `.json` 文件、运行 `pip install`、联网下载字体或额外执行 `ffmpeg` 转码。
     - 本 Skill 只交付唯一 `.mp4` 视频，严禁交付交互 HTML 页面或网页卡片。

4. **按 stdout JSON 状态推进与私下视觉质检**：
   - 脚本退出码 `0` 时，`stdout` 输出单个 JSON，包含 `artifact.relative_path`（最终 MP4）与 `qa.keyframes_relative_path`（`work/qa_keyframes.png` 6 帧 2×3 联系表）。
   - **私下质检与发布严格隔离**：先用宿主文件查看能力**仅私下读取** `qa.keyframes_relative_path` 核验画面质量，切勿在质检阶段发布该联系表。
   - **视觉验收门槛**：
     - 上下等分中线清晰对齐，上半幅天空呈柔和淡紫至粉红径向渐变，星尘闪烁自然；
     - 云朵与外圈断瓣星形窗口清晰露出与下半幅 1:1 等比例的原照主体，无畸变或裁切错位；
     - 断网 Wi-Fi 图标与 4 行提示居中锐利、易读不截断；
     - 下半幅 3 处打字机短词清晰完整、无缺字方块、不遮挡关键五官或核心亮点；
     - 19 颗落星自第 0.29 秒起自然飘落，越过中线后由深紫清晰翻转为柔光浅粉。
   - 若构图焦点偏移或文案位置欠佳，全任务最多进行 **1 次**有明确依据的 JSON 修正（如微调 `focus` 或精简文案）并重跑同一命令，重新私下验收。

5. **仅发布唯一最终 `.mp4` 并收尾**：
   - 视觉验收全部通过后，通过宿主媒体发布通道**仅发布唯一最终**的 `.mp4` 视频文件（`artifact.relative_path`）。
   - 若宿主工具将**读取列表与发布列表分开**，将最终 `.mp4` 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 或其他 `work/` 内部文件混入发布列表。
   - 确认发布成功后，用简洁自然的中文简短回复结果，不向用户暴露沙箱路径、错误码、内部工具名或脚本文件名。

---

## 常用配置示例

```text
# 1. 按画面主体定制三处短词（无声，必填贴合画面内容的 captions）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/pink_weather' --config-json '{"source": "inputs/coffee.jpg", "captions": ["iced latte", "slow day", "warm cup"]}'

# 2. 自定义主体焦点与中英混排短词
python3 '<包相对路径>/scripts/render.py' --out 'outputs/pink_weather' --config-json '{"source": "inputs/portrait.jpg", "focus": [0.5, 0.44], "captions": ["daydream", "午后微风", "soft pink"]}'
```

---

## 随包资源

- `scripts/render.py`：离线确定性双拼视频渲染与 `ffmpeg` H.264 管道编码脚本。
- `references/params.md`：完整 JSON 字段定义、构图焦点调优与错误码说明。
- `assets/fonts/Inter-SemiBold.ttf`：云内断网提示无衬线字体。
- `assets/fonts/CourierPrime-Regular.ttf`：下半幅复古打字机衬线短词字体（还原参考原片细笔打字机质感）。
- `assets/fonts/NotoSansSC-Bold.ttf`：简体中文离线兜底字体。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 授权文本。

---

## 停止准则

- 任意纵横比与景别照片均可直接出片，不因构图紧凑或尺寸问题拒绝用户照片。
- 修正达到 1 次上限后仍无法通过视觉验收，或沙箱缺少 `ffmpeg`、媒体发布受阻时立即停止，用自然简洁的中文如实说明状态，**绝不发布缺陷视频**。
