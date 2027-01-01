# 字体与测试包范围

此包用于 WorkBuddy 导入试用。敬峰字体为本机原文件复制；崇羲和全字库说文按需从公开来源下载并校验 SHA-256，不修改其字体数据。预览说明字体经过 OFL 允许的子集化与重命名。渲染中的缩放、笔画平衡、做旧发生在图像 mask 上。超世纪测试字体未包含。

- 崇羲篆体：轻量版从敬峰作者公开仓库的 fonts/chongxi_seal.otf 下载（URL 与校验值见 fonts.json）。这是崇羲的再分发文件，不因位于 OFL 仓库中而改变它自己的 CC BY-ND 许可。王心怡书写、中央研究院小學堂发布。CC BY-ND 3.0 Taiwan 或后续版本，允许商业利用和原件分发，要求署名并禁止改作。保留 references/chongxi-NOTICE.txt。官方条款没有单独解释本工具的位图字形调整，不能以“不改字体文件”为由直接保证所有加工结果均不受 ND 限制；公开收费发布前仍需厘清此边界。https://xiaoxue.iis.sinica.edu.tw/chongxi/copyright.htm
- 全字库说文解字：官方仍提供此字体，网站的政府资料开放授权支持开发产品及服务，并要求显名。保留 references/shuowen-NOTICE.txt 和来源说明。下载使用官网地址，只有与清单 SHA-256 一致的文件才会进入缓存。https://www.cns11643.gov.tw/downloadList.jsp?ID=2&ID2=20
- 敬峰中山王篆：Jingfeng Liu，SIL OFL 1.1；本机字体内置完整许可。保留 references/jingfeng-OFL.txt。可以随软件出售，不能单独销售字体；字体自身继续遵循 OFL，不能将其改为本工具的专有许可。若修改字体数据，要遵循 Reserved Font Name 要求。文件名 V3.5 与字体内部 Version 2.0 不一致，已按原文件保留。https://github.com/SuperMate-Ai/JFZSKSealScript
- 芫荽 Iansui：已对子集化后的固定 UI 字符重命名为 Seal Preview UI，仅用于预览说明。衍生字体继续采用 SIL OFL 1.1；保留 references/iansui-OFL.txt。https://github.com/ButTaiwan/iansui

每个篆书字体的使用版本 SHA-256 与来源 URL 见 assets/fonts.json。以上不是对未知版本、未知字体来源或所有输出用途的统一授权承诺。
