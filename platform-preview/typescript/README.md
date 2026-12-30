# 在口袋电机 Dev 开发服务插件

「学习计划」负责界面输出和进度，「书目服务」负责选书。两个插件各自编译为独立的 `.sdplugin`。它们共享[书目契约](examples/books.ts)，不引用对方的实现，也不需要 Android 项目或校园账号。

## 从源码开始

需要 Node.js 20+、npm 和 Python 3.10+。首次安装开发依赖需要联网。之后可在本地编译，设备无需 Node.js。以下命令从 SDK 根目录开始。

```sh
cd platform-preview/typescript
npm ci --ignore-scripts
npm run build
npm test
```

默认在仓库的 `dist/platform-preview/` 生成 `demo.library.sdplugin`、`demo.planner.sdplugin` 和 `demo.enrolments.sdplugin`。也可单独构建一个目录。

```sh
npm run build -- examples/demo.planner
python -B ../plugin.py check ../../dist/platform-preview/demo.planner.sdplugin
```

在 Windows 上默认使用 `python`，其他系统使用 `python3`。环境变量 `PYTHON` 可指定解释器路径。编译器严格检查 TypeScript 和 `invoke` 类型，将本地模块和 SDK 合并为单个 ES 模块，并调用 Python 工具校验与打包。构建过程不加载插件脚本。通过校验的清单和 `main.js` 同时写入 `dist/typescript/<插件 ID>/`，方便检查实际发布内容。Windows 保留设备名沿用[预览工具](../README.md)的文件名前缀约定。

### 验证书目服务和学习计划

1. 从插件管理导入两个包，或直接安装同名内置示例。同一 ID 只安装一份。
2. 打开「学习计划」的插件设置，为「推荐书目」选择「书目服务」。返回详情主动运行。初始输出为第 1 次学习计划，读《数据结构》20 页，累计 20 页。
3. 再运行一次，确认累计 40 页。修改提供者的书名或使用者的阅读页数并保存，下一次运行将使用新设置。
4. 清除来源选择或停用书目服务，学习计划应无法继续。重新授权后运行，检查累计阅读量只计成功的运行。

示例不访问真实图书馆，也不读取个人数据。源码位于[学习计划](examples/demo.planner/main.ts)和[书目服务](examples/demo.library/main.ts)。

## 学校会话查询

Dev 38 的[教务查询](examples/demo.enrolments/main.ts)通过用户指定的模拟账号查询学期课程。会话、策略和请求都由宿主管理，插件选择查询参数、验证响应、计算学分并展示结果。示例使用本地模拟教务，不连接学校，不需要真实凭据。

1. 安装内置「上海电机学院适配器示例」，再安装「教务查询」，或从本地导入编译得到的 `demo.enrolments.sdplugin`。每个插件标识只安装一份。
2. 选择第一个模拟账号，授权教务查询读取课程并运行。默认秋季学期有三门课，合计 9 学分。将「查询学期」改为「春季学期」，再次运行应显示两门课，共 7 学分。
3. 切换到第二个模拟账号，重新授权后查询春季学期。此时正常返回空列表，显示「本学期暂无课程」。撤销授权后再运行，检查宿主是否引导重新授权。不要把查询失败当成空列表。

### 格式 5 清单

[示例清单](examples/demo.enrolments/manifest.json)继承格式 4 的字段和服务接口，保留 `"execution": "service@1"`。以下片段展示与查询有关的字段。

```json
{
  "format": 5,
  "dependencies": { "school.sdju": "1.0.0" },
  "permissions": ["school.query"],
  "requests": [
    {
      "provider": "school.sdju",
      "session": "sdju.jwgl.session@1",
      "operation": "demo.enrolments.read"
    }
  ]
}
```

- `permissions` 必须含 `school.query`，可按需声明 `local.storage` 和 `local.events`。
- `requests` 为 1 至 8 项数组。每项只能包含上述三个字符串字段。`provider` 必须出现在 `dependencies`，并由对应适配器提供完整、版本匹配的会话能力。插件依赖版本与会话能力主版本独立判断。
- 同一 `session` 绑定一个提供者，可声明多个不同操作。每个 `session` 和 `operation` 的组合只能出现一次。当前插件不能将该会话同时声明在普通 `requires` 或 `provides` 中。`operation` 遵循[点分标识规范](../README.md#包规范)。
- 清单只声明需求。Dev 38 仅开放内置示例适配器的上述模拟只读操作。用户需单独授权，模拟账号切换、退出或会话过期后需重新授权。同名适配器不能自动获得信任。

### 请求与返回

```ts
const body = await ctx.session.query(
  'sdju.jwgl.session@1',
  'demo.enrolments.read',
  { term: 'fall' },
)
```

第三个参数为只读字符串映射，最多 8 对，键匹配 `[a-z][a-z0-9_-]{0,31}`，每个值最多 128 个 UTF-8 字节。示例操作只接受 `term` 一个参数，值为 `fall` 或 `spring`。一次运行最多查询 4 次，包括嵌套调用。插件不能设置任意地址、方法、请求头、账号或重定向。宿主在发送请求前和返回结果前检查授权。

成功时返回响应正文字符串。示例格式为 `{"term":"fall","courses":[{"name":"高等数学","credits":4}]}`。先解析 JSON，核对学期与请求一致，再验证每项的课程名和学分。请求被拒绝或返回值缺失时 SDK 抛出 `ServiceError`。凭据、Cookie 和响应头不进入插件。

原始消息为 `{"op":"query","session":"sdju.jwgl.session@1","operation":"demo.enrolments.read","params":"{\"term\":\"fall\"}"}`，其中 `params` 是 JSON 字符串。返回信封沿用文末的入口协议。

## 创建自己的插件

在 `examples/` 复制一个示例目录，修改 `manifest.json` 里的 ID、名称和能力声明，再编辑 `main.ts`。编译命令也接受其他本地源码目录。`@sdjupocket/sdk` 是本工具提供的[类型和实现](src/index.ts)，由编译器解析并打入目标文件。运行环境不提供 DOM、Node.js、任意文件、外部模块加载或直接网络接口。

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

### 格式 4 清单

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
| `await ctx.session.query(session, operation, params)` | 经宿主授权读取响应正文，需要格式 5 和 `school.query`。参见[学校会话查询](#学校会话查询) |
| `await ctx.storage.set(key, value)`、`await ctx.storage.remove(key)` | 写入或删除本插件的普通数据，需要 `local.storage`，不存凭据 |
| `await ctx.events.emit(topic, value)` | 提供者仅在被调用期间向直接调用方发送一条事件 |
| `await ctx.events.poll(capability, topic)` | 仅消费当前选定提供者的下一条匹配事件，空队列返回 `null` |

两端均须声明 `local.events` 才能收发事件。服务通过带主版本的能力名定位，由宿主确定调用者和提供者，插件不能指定其他包的存储地址或收件人。`key` 和 `topic` 均需匹配 `[a-z][a-z0-9_-]{0,31}`。本地数据与事件的变更在整次运行成功时一起提交。异常、取消或被拒绝时不要假定写入成功。SDK 的 `ServiceError.code` 提供桥接失败分类。

### 原始入口协议

使用其他构建工具时，单文件入口应导出 `async function invoke(input, exchange)`。`input` 含 `settings`、`kind`、`capability` 和 `payload`。手动运行时 `kind` 为 `run`，后两项为空字符串。被调用时 `kind` 为 `call`，后两项为完整能力名和请求文本。返回非空纯文本，遵循[计算插件的文本限制](../README.md#编写-compute1)，最多 4096 个 UTF-8 字节、32 行。

`exchange` 在隔离工作线程上按次交换 JSON 字符串。请求对象用 `op` 指定操作，剩余字段严格对应上表，包括 `query(session, operation, params)`、`call(capability, payload)`、`get(key)`、`set(key, value)`、`remove(key)`、`emit(topic, value)`、`poll(capability, topic)`。成功结果为 `{ok: true, value: string | null}`，失败结果为 `{ok: false, error: string}`。单条请求或响应不超过 16384 个 UTF-8 字节。`payload`、存储值和事件值各不超过 2048 个 UTF-8 字节。SDK 将接口包装为 Promise，跨插件调用依然有预算，应显式等待每个操作，不依赖并行调度。
