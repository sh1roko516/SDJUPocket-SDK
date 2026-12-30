# 服务插件的本地备份

口袋电机 Dev 47 的服务插件可以让用户单独备份某一类私有数据。插件负责确定导出范围、校验数据和合并记录。宿主负责文件选择、账号与插件校验，以及导入事务的最终提交。

## 接入

在 `service@1` 插件清单里声明 `local.storage`，将 `local.backup@1` 加入 `provides`，并在 `samples` 中写明备份内容。预览文字会影响用户是否愿意导出这些数据，请说明涉及哪些个人信息。

```json
{
  "permissions": ["local.storage"],
  "provides": ["local.backup@1"],
  "samples": [
    { "capability": "local.backup@1", "preview": "收藏的图书和个人标签" }
  ]
}
```

在 `definePlugin` 中提供 `backup(ctx: BackupContext, payload: string)`。返回类型为 `string` 或 `Promise<string>`，内容使用紧凑 JSON。宿主单独传入 `kind = "backup"` 和 `capability = "local.backup@1"`。常规 `call`、`trial`、`run` 不能访问备份接口。

| 操作 | payload | 插件返回示例 |
| --- | --- | --- |
| 导出 | 空字符串 | `{"total":1,"data":{"version":1,"items":["示例图书"]}}` |
| 导入 | 原样传回导出时的完整字符串 | `{"total":1,"added":1,"skipped":0}` |
| 再次导入同一文件 | 同上 | `{"total":1,"added":0,"skipped":1}` |

## 事务与兼容性

- SDK 跳过常规 `activate` 和 `deactivate`。`BackupContext` 仅提供 `storage`，导出只允许 `get`，导入可调用 `get`、`set`、`remove`。插件无法通过该上下文调用学校会话、其他服务或页面操作。
- 导出应按白名单选择字段。避免备份缓存、凭据、会话、授权、临时状态和本机修订号。导出正文最多 11,000 个 UTF-8 字节，注意汉字和表情占用多个字节。
- 在 `data` 中保存格式版本。在写入前校验完整输入，包括字段、类型、数量、长度、版本和本地剩余空间。发现损坏或不兼容时抛错，交给宿主丢弃事务。
- 建议以业务内容查重，保留本地修改，为新增记录分配本机标识。`total` 是文件内的记录数，`added` 是新增数，`skipped` 是跳过数，三者均为非负整数，且 `total = added + skipped`。文件中全部记录都已存在时不写入。
- 插件返回成功只表明导入方案已准备好。用户取消、切换账号或授权过期等情况都可能使宿主放弃事务。所有变更都应通过本次提供的存储上下文提交。

[返回开发说明](README.md)
