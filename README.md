# 0513源 · 越狱插件源

面向已越狱 iOS 设备的 APT 源，Sileo / Zebra 通用，提供 `iphoneos-arm64`（rootless）与 `iphoneos-arm64e`（RootHide）双版本。

**源地址**：`https://sevexs.github.io/`

## 收录内容

共 24 个包，分为 5 类：

| 分类 | 数量 | 内容 |
| :--- | ---: | :--- |
| 微信增强 | 12 | MikotoHelper、HBWechatHelper、ThemeBox、WCPulse、MiYou、PKCWeChatTools、hang、wcplugins 等 |
| QQ 增强 | 4 | QQ会员自动签到、QQ彩虹糖、QQGroupScan、QQ设备模拟 |
| 去广告净化 | 4 | 惠生活跳转、乐校通去广、人民的高德、红果净化 |
| 分屏多任务 | 3 | Stheno、split-view-pro、floatingView |
| 界面美化 | 1 | 页面圆角 |

## 目录结构

| 路径 | 说明 |
| :--- | :--- |
| `debs/` | 插件安装包，构建索引的唯一数据源 |
| `Packages` / `Packages.gz` | 由 `debs/` 生成的包索引，勿手改 |
| `Release` | 源元信息，含 `Packages` 的 MD5 / SHA256 |
| `sections.json` | 分区配置：`orig` 匹配 deb 原始 Section，认领不到的归入「插件」 |
| `overrides.json` | 包名、简介覆盖 |
| `scripts/categories.json` | 插件下载页的分类与关键词 |
| `debs.html` | 手机端插件下载页，构建时自动生成 |
| `index.html` | 源落地页，含 Sileo / Zebra 一键添加 |

## 构建

添加或删除 `debs/` 下的包后，push 触发 `.github/workflows/build-repo.yml` 自动重建索引；本地重建：

```bash
bash scripts/make-index.sh
```

依赖 `apt-ftparchive`（`apt-utils`）与 `python3`。`Packages`、`Packages.gz`、`Release`、`debs.html` 全部由脚本生成，不要手动编辑。
