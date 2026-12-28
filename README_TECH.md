# MEOMEO · AI桌宠制作器技术说明

## 1. 当前架构

```text
PyQt5 Windows 桌面壳
  └─ 本地 HTML/CSS/JS 双语界面
       ├─ 上传宠物照片、选择动作
       ├─ 选择厂家 / 模型 / 填写用户自己的 API Key
       └─ 调用 127.0.0.1:8000
            └─ FastAPI 本地后端
                 ├─ providers/MiniMax H3（多参考图）
                 ├─ providers/火山方舟 Seedance 2.0
                 ├─ 下载生成视频到本机
                 ├─ OpenCV 去白底并均匀切 30 帧
                 └─ 打包 ZIP → QWebChannel 安装 → 重启受管 Shimeji
```

界面、API Key、本地生成结果和桌宠安装都在用户电脑完成。厂家适配器只负责创建任务、轮询状态和取得结果地址。

## 2. 厂家模型目录

模型信息集中在 `providers/catalog.py`。UI 使用稳定的内部 ID，例如 `minimax-h3`；发送给厂家时才换成真实 API Model ID，例如 `MiniMax-H3`。

| 厂家 | 界面型号 | API Model ID | 状态 |
| --- | --- | --- | --- |
| MiniMax | MiniMax H3 | `MiniMax-H3` | 默认启用；支持侧面、背面参考图 |
| 火山方舟 | Seedance 2.0 | `doubao-seedance-2-0-260128` | 启用 |
| 火山方舟 | Seedance 2.5 | 未公开核实 | 预留、禁用 |

禁用型号仍可展示产品路线，但后端会再次拒绝调用，避免前端绕过后产生付费错误。

首批用户面向中国大陆，因此 MiniMax 默认 Base URL 使用中国开放平台 `https://api.minimaxi.com`。国际版后续可作为独立地区配置增加，不能混用两站 Key。

## 3. 本地 API

- `GET /api/health`：本地服务健康检查
- `GET /api/providers`：厂家与模型目录
- `POST /api/generate`：校验图片、调用厂家、下载视频并生成本地预览
- `POST /api/convert`：只接受本机生成的 `video_id`，不接受任意 URL

旧版注册、积分、模拟支付、Coze PAT 和 Workflow ID 路由已经移除。

## 4. 安全边界

- 服务只监听 `127.0.0.1:8000`。
- CORS 只允许本地文件界面与本机地址。
- API Key 不写日志、数据库或 `.env`。
- 上传图片限制为 JPG/PNG/WebP、单张 20MB、短边至少 256px。
- 下载视频最大 300MB，并拒绝厂家返回的本机、私网和保留地址。
- 转桌宠只接受本机生成 ID，避免任意 URL 下载。
- 动作 ZIP 在修改配置前验证路径、大小、ID 和 30 帧完整性。
- 桌宠重启只终止本程序记录且可执行文件路径匹配的 PID。

## 5. 测试策略

`python -m unittest discover -s tests -v` 会用假响应验证：

- MiniMax H3 的 `/v2/video_generation`、多参考图和任务查询链路
- Seedance 2.0 的 Model ID、创建路径和查询结果
- 401 Key 错误转成普通用户能读懂的提示
- Seedance 2.5 在没有官方 Model ID 时无法被调用

模拟测试不产生费用。真实厂家验收必须由维护者使用测试账号执行，并记录模型版本、请求 ID、费用与结果。
