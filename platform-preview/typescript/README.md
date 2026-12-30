# 在口袋电机 Dev 37 开发服务插件

「学习计划」负责界面输出和进度，「书目服务」负责选书。两个插件各自编译为独立的 `.sdplugin`。它们共享[书目契约](examples/books.ts)，不引用对方的实现，也不需要 Android 项目或校园账号。

## 从源码开始

需要 Node.js 20+、npm 和 Python 3.10+。首次安装开发依赖需要联网。之后可在本地编译，设备无需 Node.js。以下命令从 SDK 根目录开始。

```sh
cd platform-preview/typescript
npm ci --ignore-scripts
npm run build
npm test
```

默认生成两个文件，分别为仓库下的 `dist/platform-preview/demo.library.sdplugin` 和 `dist/platform-preview/demo.planner.sdplugin`。也可单独构建一个目录。

```sh
npm run build -- examples/demo.planner
python -B ../plugin.py check ../../dist/platform-preview/demo.planner.sdplugin
```

在 Windows 上默认使用 `python`，其他系统使用 `python3`。环境变量 `PYTHON` 可指定解释器路径。编译器严格检查 TypeScript 和 `invoke` 类型，将本地模块和 SDK 合并为单个 ES 模块，并调用 Python 工具校验与打包。构建过程不加载插件脚本。通过校验的清单和 `main.js` 同时写入 `dist/typescript/<插件 ID>/`，方便检查实际发布内容。Windows 保留设备名沿用[预览工具](../README.md)的文件名前缀约定。

### 在手机上验证

1. 从插件管理导入两个包，或直接安装同名内置示例。同一 ID 只安装一份。
2. 打开「学习计划」的插件设置，为「推荐书目」选择「书目服务」。返回详情主动运行。初始输出为第 1 次学习计划，读《数据结构》20 页，累计 20 页。
3. 再运行一次，确认累计 40 页。修改提供者的书名或使用者的阅读页数并保存，下一次运行将使用新设置。
4. 清除来源选择或停用书目服务，学习计划应无法继续。重新授权后运行，检查累计阅读量只计成功的运行。

示例不访问真实图书馆，也不读取个人数据。源码位于[学习计划](examples/demo.planner/main.ts)和[书目服务](examples/demo.library/main.ts)。

## 创建自己的插件

在 `examples/` 复制一个示例目录，修改 `manifest.json` 里的 ID、名称和能力声明，再编辑 `main.ts`。编译命令也接受其他本地源码目录。`@sdjupocket/sdk` 是本工具提供的[类型和实现](src/index.ts)，由编译器解析并打入目标文件。运行环境不提供 DOM、Node.js、任意文件、外部模块加载或网络接口。

以下示例只需在清单声明 `permissions: ["local.storage"]`。`requires`、`provides`、`inputs` 和 `samples` 均填空数组。

```ts
import { definePlugin } from '@sdjupocket/sdk'

export const invoke = definePlugin({
  async run({ storage }) {
    const count = Number(await storage.get('opens')) + 1
    await storage.set('opens', String(count))
    return `已运行 ${count} 次`
  },
})
```

### 清单

[格式 4 示例](examples/demo.planner/manifest.json)沿用[包规范](../README.md#包规范)的所有字段。`format` 固定为整数 `4`，`execution` 固定为 `"service@1"`。不能含原始 U+0000。格式 1、2 只预览，格式 3 仍只支持同步计算。

| 字段 | 作用 |
| --- | --- |
| `dependencies` | 指定依赖插件的最低版本，独立于服务来源选择 |
| `requires` 与 `inputs` | 每个要调用的能力都需一个标题，供用户识别和选源。完整名称包含主版本，例如 `demo.books.read@1` |
| `provides` 与 `samples` | 每个提供的能力都需一个简短静态试读。试读不会触发执行 |
| `permissions` | 仅接受 `local.storage`、`local.events`，可同时声明或都不声明 |
| `settings` | 本插件的偏好，值均为字符串。见[设置格式](../README.md#格式-2-的三个新增数组) |

### 生命周期与接口

`definePlugin` 返回异步入口。每次手动运行和每次被调用都属于独立的生命周期。SDK 依次等待可选的 `activate(ctx)`、`run(ctx)` 或 `call(ctx, request)`，最后在 `finally` 中等待可选的 `deactivate(ctx)`。抛出异常时仍尝试清理。进程被取消或强行回收时无法保证清理函数执行。不要依赖全局变量、后台计时器或跨调用的对象引用。

| 接口 | 行为 |
| --- | --- |
| `ctx.settings` | 本插件经宿主检查的设置，只读 |
| `await ctx.call(contract, request)` | 向用户为该能力选定的提供者发送 JSON，请求与响应分别由 `Service<Q, R>` 的解码函数检查 |
| `await serve(contract, request, handler)` | 在 `call` 中检查能力与请求、执行处理器，并返回经过校验的 JSON 文本 |
| `await ctx.storage.get(key)` | 读取本插件的字符串，缺失时为 `null` |
| `await ctx.storage.set(key, value)`、`await ctx.storage.remove(key)` | 写入或删除本插件的普通数据，需要 `local.storage`，不存凭据 |
| `await ctx.events.emit(topic, value)` | 提供者仅在被调用期间向直接调用方发送一条事件 |
| `await ctx.events.poll(capability, topic)` | 仅消费当前选定提供者的下一条匹配事件，空队列返回 `null` |

两端均须声明 `local.events` 才能收发事件。服务通过带主版本的能力名定位，由宿主确定调用者和提供者，插件不能指定其他包的存储地址或收件人。`key` 和 `topic` 均需匹配 `[a-z][a-z0-9_-]{0,31}`。本地数据与事件的变更在整次运行成功时一起提交。异常、取消或被拒绝时不要假定写入成功。SDK 的 `ServiceError.code` 提供桥接失败分类。

### 原始入口协议

使用其他构建工具时，单文件入口应导出 `async function invoke(input, exchange)`。`input` 含 `settings`、`kind`、`capability` 和 `payload`。手动运行时 `kind` 为 `run`，后两项为空字符串。被调用时 `kind` 为 `call`，后两项为完整能力名和请求文本。返回非空纯文本，遵循[计算插件的文本限制](../README.md#编写-compute1)，最多 4096 个 UTF-8 字节、32 行。

`exchange` 在隔离工作线程上按次交换 JSON 字符串。请求对象用 `op` 指定操作，剩余字段严格对应上表，包括 `call(capability, payload)`、`get(key)`、`set(key, value)`、`remove(key)`、`emit(topic, value)`、`poll(capability, topic)`。成功结果为 `{ok: true, value: string | null}`，失败结果为 `{ok: false, error: string}`。单条请求或响应不超过 16384 个 UTF-8 字节。`payload`、存储值和事件值各不超过 2048 个 UTF-8 字节。SDK 将接口包装为 Promise，跨插件调用依然有预算，应显式等待每个操作，不依赖并行调度。
