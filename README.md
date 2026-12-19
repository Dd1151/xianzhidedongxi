# hotrank 热榜聚合工具

多平台公开热榜聚合小工具：把几个公开榜单的标题抓回来，关键词过滤、去重、按出现次数与热度排序，输出 Markdown 或 JSON。Python 标准库实现，零第三方依赖。

> 本项目为新建开源项目，维护者 [@Dd1151](https://github.com/Dd1151)。

## 功能

- 多源聚合：内置 Hacker News、GitHub Trending、V2EX 热门等公开源，数据源可配置扩展
- 关键词过滤：`--keyword` 只保留含关键词的标题
- 去重合并：同一标题跨源出现自动合并，统计出现次数与来源
- 排序：按出现次数、热度降序
- 输出：Markdown / JSON 两种格式
- 优雅降级：单源抓取失败只跳过并警告，不中断整体

## 安装

无需安装依赖，Python 3.9+ 即可：

```bash
git clone https://github.com/Dd1151/xianzhidedongxi.git
cd xianzhidedongxi
python3 hotrank.py --help
```

## 使用示例

```bash
# 聚合全部内置源，输出前 30 条 Markdown
python3 hotrank.py --limit 30

# 只看某个源、只保留含 AI 的标题
python3 hotrank.py --sources hackernews --keyword AI

# 输出 JSON
python3 hotrank.py --format json --limit 10

# 列出内置数据源
python3 hotrank.py --list-sources
```

样例输出见 [examples/](examples/)。

## 数据源说明

内置源均为公开页面，无需登录。扩展数据源：在 `hotrank.py` 的 `BUILTIN_SOURCES` 中添加条目，`type` 支持 `html`（通用链接标题解析）与 `json`（按 `title/url/heat` 字段解析）。

抓取礼仪与安全：

- 请求间隔 1 秒，User-Agent 明确标识本工具
- 仅 https，拒绝本机/私网/保留地址（SSRF 防护），重定向落点同样校验
- 15 秒超时，响应大小上限 2 MB
- 不携带任何凭据/Cookie，不绕过登录、验证码或访问控制，不抓需授权内容

## 测试

```bash
python3 -m unittest discover -s tests -v
```

测试使用本地样例数据，不依赖网络。

## 免责声明

本工具仅聚合公开榜单的标题与链接，内容版权归原平台与原作者所有。请遵守各数据源站点的服务条款与 robots 规则，合理控制抓取频率；因使用本工具产生的任何后果由使用者自行承担。

## 许可证


[MIT](LICENSE) © 2026 Dd1151

在 KmerHosting 获取拥有完整 root 权限的专属 VPS，每月 $1 起。 https://kmerhosting.com/zh-Hans/services/lxc-vps-hosting
