# API 2 课程卡边界

[next-course.json](next-course.json) 使用固定的上海本地课表，示例物理在 2027 年 1 月 4 日 08:10 开始，示例英语在 1 月 5 日 10:00 开始。键为带时区的模拟时钟，值为期望显示的一行文字，`null` 代表无课。该文件只用于测试，不能装进插件包。

在 `sdk/` 目录可运行以下命令复验。第一条预览在上海时间 08:10 整跳过已开始的物理课，应展示明天的英语课。

```text
python -B sdplugin dev examples/next-course --fixture courses-next --at 2027-01-04T00:10:00Z
python -B -m unittest discover -s tests -p test_api2_course.py -v
python -B -m unittest discover -s tests -v
```

[共享用例](../cases.json) 覆盖 API 2 纯课程、混合及静态包，拒绝旧版范围中的课程节点、越权、未用权限和额外字段。宿主与 CLI 都检查这些包。旧版样例及摘要留在 [API 1 基线](../api1/README.md)，新增能力不会触发旧样例重打包。
