# My Buddy · V1.0

三件事，一个链接：<https://lai-shao.github.io/my-buddy-prototype/>

| 标签 | 内容 | 地址 |
|---|---|---|
| **PRD** | 由 docx 转成的网页版，左侧目录、全文搜索 | `prd/` |
| **原型** | 11 个界面，左侧切换，点击看原图 | `proto/` |
| **交互参考** | 高保真可运行的单文件实现 | `reference/` |

## 结构

```
index.html          三个标签的外壳
prd/index.html      PRD 阅读页（生成物，勿手改）
proto/index.html    原型浏览页
reference/index.html 交互参考（单文件实现）
prototype/          Axure 导出，可点原型
assets/shots/       11 张原型截图（界面 2880×1600）
docs/               PRD 的 docx / pdf 原件
tools/build_prd.py  由 docx 生成 prd/index.html
```

## 更新 PRD

改完 docx 后：

```bash
cp "新的 PRD.docx" docs/My-Buddy-PRD-V1.0.docx
python3 tools/build_prd.py
```

`prd/index.html` 会被重新生成，然后提交推送即可。
