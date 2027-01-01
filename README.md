# SKILLS 归档说明

本目录用于归档本机 WorkBuddy Skill 的版本化备份，与 GitHub 公开仓库保持同一套版本与产物。

## 目录约定

- 每个 skill 单独打成一个 zip，命名格式：`skill名_v版本号_YYYY-MM-DD.zip`
- 同一 skill 有多个版本时**保留全部历史版本**，不覆盖旧包
- 根目录 `README.md` 为目录索引与规则说明，`版本日期说明.md` 为版本、日期与变更记录
- 打包时排除 `.git/`、`.deps/`（本地 Python 依赖缓存，可由 `requirements.txt` 重建）、`__pycache__/`、`*.pyc`、`.DS_Store`

## 归档来源与范围

- 本机用户级目录：`~/.workbuddy/skills/`（共 6 个 skill，含从技能市场/GitHub 安装的）
- 项目级目录：`<项目>/.workbuddy/skills/`，如有新增一并归档
- 历史归档：资料库同级 `SKILL` 文件夹中已有 3 个 zip（材料费填写技能、uestc-cwbs-voucher-download、formal-docx-table），为更早的单独归档，未在本机用户级目录中

## 常驻维护规则

1. 从 GitHub 或技能市场安装新 skill 后：先做脱敏审计，再打包成 `skill名_v版本号_当日日期.zip` 上传本目录，并在 `版本日期说明.md` 追加一行。
2. 对现有 skill 有更新时：打包新版本 zip 上传（旧版保留），更新 `版本日期说明.md` 中的版本号、日期与变更摘要。
3. 同步 GitHub 公开仓库时：使用与本目录相同的版本包与说明文档。
4. 公开前审计清单：密钥/令牌/凭证、本机绝对路径与用户名、内网域名与 IP、外发网络请求、脚本危险操作、第三方许可与再分发权限。

## 脱敏审计结论（2027-01-01）

6 个 skill 全部扫描 `SKILL.md`、脚本、配置文件与资源文本：

- **未命中**：API key / token / 密码 / 私钥、本机绝对路径、用户名、内网地址
- **合规提示 1**：`github-skill-finder` 的 `SKILL.md` 声明 `license: Proprietary`，公开仓库再分发需确认授权；资料库私有归档不受影响
- **合规提示 2**：`seal-engraving-generator` 含第三方字体与许可文件（CC BY-ND 3.0 Taiwan、政府资料开放授权、SIL OFL 1.1），其说明写明「用于 WorkBuddy 导入试用」；公开分发须保留 `references/*-NOTICE.txt` 与 OFL 许可，且 ND 条款下的加工结果边界需自行厘清
- **体积处理**：`seal-engraving-generator` 的 `.deps/` 为 100 MB 本地依赖缓存，已排除，保留 `requirements.txt` 可重建

## 当前版本清单

| Skill | 版本 | 归档日期 | 来源 | 文件数 | 包大小 |
|---|---|---|---|---|---|
| autoskill | 1.0.0 | 2027-01-01 | 本地 | 2 | 11.9 KB |
| github-skill-finder | 1.0.0 | 2027-01-01 | 技能市场 | 2 | 4.7 KB |
| guwenzi-lookup | 1.0.0 | 2027-01-01 | 技能市场 | 11 | 57.1 KB |
| logo-design | 1.0.0 | 2027-01-01 | 本地 | 1462 | 3.8 MB |
| mobile-app-ui-design | 1.0.0 | 2027-01-01 | 本地（git clone） | 5 | 12.1 KB |
| seal-engraving-generator | 0.1.4 | 2027-01-01 | 技能市场 | 24 | 13.3 MB |

版本号取自各 skill 的 `SKILL.md` frontmatter 或 `_skillhub_meta.json`；未声明版本的按 `1.0.0` 作为首次归档基准。
