# 参数与字段说明 · pink-weather-diptych

## 固定输出规格

- **画幅与分辨率**：`720 × 960`（3:4 竖屏，上下等分各 `720 × 480`）
- **帧率与时长**：`30 fps`，共 `90` 帧，`3.00` 秒
- **视频编码**：H.264（`libx264`）、`yuv420p`、`+faststart`、默认 `crf=18`
- **默认音频**：无声（`audio_mode: "mute"`）；可选 `"synth"` 离线合成柔光八音盒音轨（AAC 128k）或传入本地配乐路径
- **质检产物**：`<out>/work/qa_keyframes.png`（6 帧 2×3 联系表，仅内部质检，严禁对外发布）

## JSON 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `source` | `string` | 必填 | 用户上传照片的沙箱相对路径（兼容别名 `photo` / `image` / `photos[0]`） |
| `focus` | `[number, number]` | `[0.5, 0.5]` | 封面裁切焦点归一化坐标 `[fx, fy]`（0.0–1.0），上下双拼共享同一 1:1 比例源图 |
| `captions` | `string[3]` | `["milk tea", "afternoon", "pink pink"]` | 下半幅 3 处打字机短词（依次为右上、左中、右下）；默认纯英文（仅用户明确要求时支持中文兜底） |
| `notice` | `string[4]` | 原版 4 行英文断网天气提示 | 上半幅云内 4 行提示文本（标题、说明 1、说明 2、底部引导），默认保持纯英文（仅用户明确要求时支持中文兜底） |
| `text` | `string[]` | 同上 | 兼容统一数组写法：前 3 项映射 `captions`，第 4–7 项映射 `notice` |
| `drift` | `number` | `1.0` | 手持微晃幅度倍率（`0.0` 为静止，建议 `0.5–1.5`） |
| `shower_count` | `integer` | `19` | 跨中线变色落星数量（0–40，默认 19 颗） |
| `speed` | `number` | `1.0` | 动效节奏倍率（0.5–2.0） |
| `seed` | `integer` | `42` | 确定性随机种子（控制 162 颗星尘与落星轨迹） |
| `audio_mode` | `string` | `"mute"` | `"mute"`（无声）或 `"synth"`（离线合成轻柔八音盒音轨） |
| `bgm` | `string` | 无 | 可选本地音频相对路径（优先级高于 `audio_mode`） |
| `crf` | `integer` | `18` | H.264 压缩质量（14–28，越小越清晰） |

## stdout 返回结构

```json
{
  "status": "success",
  "artifact": {
    "relative_path": "outputs/pink_weather/final.mp4",
    "format": "mp4",
    "width": 720,
    "height": 960,
    "fps": 30,
    "duration": 3.0,
    "audio": "mute"
  },
  "qa": {
    "keyframes_relative_path": "outputs/pink_weather/work/qa_keyframes.png"
  },
  "checks": {
    "glyph_coverage": "ok",
    "external_network_urls": 0
  },
  "visual_review": "not_performed"
}
```

## 常见错误码与处置

- `INVALID_CONFIG`：检查 `--config-json` 是否为合法单行 JSON，英文撇号在 Shell 单引号内是否写成 `'\''`。
- `SOURCE_NOT_FOUND` / `INVALID_IMAGE`：核对照片投放后的相对路径是否存在且为有效图片格式。
- `MISSING_FFMPEG` / `FFMPEG_FAILED`：沙箱缺少或无法执行 `ffmpeg`，停止任务并向用户如实说明。
