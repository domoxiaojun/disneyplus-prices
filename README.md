# Disney+ 全球订阅价格

**[在线查 Disney+ 价格](https://hub.domob.org/streaming)**（流媒体比价） · [DomoPrice 全球价格查询](https://hub.domob.org/)（流媒体、App Store、Steam 等）

本仓库每周采集不同市场的 Disney+ 公开订阅报价，保留原报价币种，并用当次汇率换算成人民币。数据适合比价和趋势分析，不是实时购买报价。

## 获取和使用数据

| 文件 | 用途 |
| --- | --- |
| [处理后的价格 JSON](disneyplus_prices_processed.json) · [直接下载](https://raw.githubusercontent.com/domoxiaojun/disneyplus-prices/main/disneyplus_prices_processed.json) | 推荐用于展示。按市场代码组织，包含套餐、原币及人民币月价／年价，以及 Premium 月费榜单。 |
| [原始采集 JSON](disneyplus_prices.json) · [直接下载](https://raw.githubusercontent.com/domoxiaojun/disneyplus-prices/main/disneyplus_prices.json) | 保留采集时记录的套餐、报价文本和页面发布日期，可用于核对或重新处理。 |
| [历史归档](archive/) · [变更记录](CHANGELOG.md) | 用于复盘某次报价和比较变化。归档保留原始和处理后的两份快照。 |

- 解析处理后 JSON 时，将 `_top_10_cheapest_premium_plans` 与市场条目分开。月费与年费分别展示，`null` 表示该周期未取得可用价格，不能当作零价或按另一周期倒推。
- 接入网站或应用时，推荐由后端或 CDN 定时拉取并缓存，例如每天一次，前端读取缓存即可。这样可避免每次页面访问都请求 GitHub。缓存只是接入建议，不是许可条件。
- 人民币金额是快照汇率的折算值。实际套餐、税费和结算价以当地 Disney+ 页面及付款环节为准。

## 📂 项目结构

```
├── disney.py                           # 主爬虫脚本
├── disney_rate_converter.py            # 汇率转换器
├── disney_price_change_detector.py     # 价格变化检测器
├── disney_publish_guard.py             # 发布前市场覆盖检查
├── disney_changelog_archiver.py        # CHANGELOG归档器
├── requirements.txt                     # Python依赖
├── .env.example                         # 环境变量示例
├── .gitignore                           # Git忽略文件
├── CHANGELOG.md                         # 价格变化记录
├── archive/                             # 历史数据归档目录
│   ├── 2025/                          # 2025年数据
│   └── ...
├── changelog_archive/                   # CHANGELOG历史归档
│   ├── disney_changelog_2026-10.md    # 2026年10月变化记录
│   └── ...
├── .github/workflows/
│   └── weekly-disney-scraper.yml       # 主自动化工作流
├── tests/                              # 离线回归测试
├── LICENSE                             # 代码：MIT
├── LICENSE-DATA                        # 结构化价格数据：CC0 1.0
└── README.md                            # 项目文档
```

## 🚀 快速开始

### 1. 克隆项目
```bash
git clone https://github.com/domoxiaojun/disneyplus-prices.git
cd disneyplus-prices
```

### 2. 安装依赖
```bash
pip install -r requirements.txt
playwright install
```

### 3. 配置API密钥（必需！）
```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，添加你的API密钥
API_KEY=你的API密钥
```

**重要**: 汇率换算步骤需要 OpenExchangeRates API 密钥。仅消费已发布数据无须配置密钥：
1. 访问 [OpenExchangeRates](https://openexchangerates.org/)
2. 注册账户并查看所选套餐的限额
3. 获取你的API密钥

### 4. 手动运行
```bash
# 完整流程：爬取数据 → 转换汇率 → 检测变化
python disney.py
python disney_rate_converter.py
python disney_price_change_detector.py

# 或者单独运行各个组件
python disney.py                           # 仅爬取数据
python disney_rate_converter.py           # 仅转换汇率
python disney_price_change_detector.py    # 仅检测价格变化
python disney_changelog_archiver.py       # 仅归档CHANGELOG (每月运行)
```

## 报价口径与验证

- 与周报同时保留本币及人民币折算。只有本币金额改变才计入涨跌；新增/移除代表采集覆盖变化，不能证明当地上线或下线。
- 按市场及实际报价币种解析，不能用地区法定货币覆盖页面标注的币种，也不补算缺失月费或年费。缺少市场配置、未解析出报价或缺汇率时，转换器会列出相关市场或币种。存在配对原始归档时，变动检测用同一转换器重算旧报价，单纯恢复覆盖不算涨跌或新套餐。
- 同一额外成员报价按其基础方案分别保留；`plan_type=add_on` 不参与独立订阅排名。普通年费必须是年总价，不用“年付折合每月”冒充。
- 可在主分支手动运行工作流，勾选 `reuse_raw` 用现有原始快照和新汇率重新生成并发布，无须重抓。
- 原始采集和换算结果分别与主分支上一版比较：各自须保留至少 90% 的既有有效市场，新增市场不能抵扣缺失。换算市场须至少有一个正数人民币月价或年价。未通过时在 Actions 摘要列出缺失市场，不生成变更日志或归档，也不推送数据。手动复用原始快照同样执行检查。
- 本地归档回归无需网络与密钥：`python -m unittest discover -s tests -v`。

## 🤖 GitHub Actions 自动化

### 自动化工作流

- [Weekly Disney Price Scraper](.github/workflows/weekly-disney-scraper.yml) 只在计划时间或手动触发时运行数据发布流程。
- [Disney price pipeline tests](.github/workflows/disney-tests.yml) 在拉取请求或推送到非主分支时运行离线测试，不发布数据。

#### Weekly Disney Price Scraper
- **时间**: 每周日UTC时间0点（北京时间周日上午8点）
- **功能**:
  - 自动爬取Disney+价格数据
  - 转换汇率为人民币
  - 检测价格变化并更新CHANGELOG
  - 归档历史数据
  - 自动提交更新到GitHub
- **支持**: 手动触发运行

### 🔐 GitHub Secrets 配置（重要！）

为了安全使用汇率API，需要在GitHub仓库中设置secrets：

#### 设置步骤：
1. 进入GitHub仓库 → **Settings** → **Secrets and variables** → **Actions**
2. 点击 **New repository secret** 添加以下密钥：

| Secret Name | Description |
|-------------|-------------|
| `API_KEY` | 你的OpenExchangeRates API密钥 |

## 归档与变更记录

- 每次通过发布检查后，将原始和处理后数据按时间戳保存到 [`archive/YYYY/MM/`](archive/)。
- [`CHANGELOG.md`](CHANGELOG.md) 区分本币涨跌、报价币种变动、新收录或不再收录的报价，以及仅汇率换算变化。历史变更记录按月保存在 [`changelog_archive/`](changelog_archive/)。
- `summaries/` 下的变动摘要由 CI 作为限期产物保存，不提交至仓库。

## 许可与免责声明

| 范围 | 许可 |
| --- | --- |
| **Domo 有权许可的项目原创代码**（脚本、工作流及测试等） | [MIT License](LICENSE)。复制或分发软件的全部或实质部分时，请保留版权声明和许可声明。 |
| **公开发布的结构化价格数据**（原始及处理后的价格 JSON、同类历史快照，以及其中的汇率换算与榜单数据） | [CC0 1.0 Universal](LICENSE-DATA)，适用于本项目有权作出该许可的部分。可复制、修改、再分发和商用，不强制署名或链接。愿意注明来源的话，欢迎写 [Domo / disneyplus-prices](https://github.com/domoxiaojun/disneyplus-prices)。 |

上述许可不涵盖 Disney、Disney+ 或其他第三方的商标、标志、原始网页内容、图像或素材，也不授予对这些内容的权利。第三方贡献、第三方权利和单独适用的许可不受影响。本项目独立维护，与 Disney 无关联，也未获其赞助或背书。代码及数据按现状提供，不保证数据完整、准确或及时。
