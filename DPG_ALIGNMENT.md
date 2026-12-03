# Digital Public Goods (DPG) alignment

GreenGrow is designed with the DPG Standard's principles in mind. This is a self-assessment; **it is not a formal DPG certification.**

| Principle | How GreenGrow addresses it |
|---|---|
| Open licence / open source | MIT licence; all source and vector graphics are self-contained open-source Python |
| Platform independence | Open-source stack only: Python, PyQt6, PostgreSQL; runs on Windows, macOS, Linux |
| Documentation | README, setup guide, sample usage, SQL schema, code comments |
| Data portability / non-PII data extraction | One-click CSV export and ZIP backup of farm tables (excluding `users` credentials); open SQL schema |
| Privacy & security | Data stays in the user's own database; salted PBKDF2-HMAC-SHA256 password hashing; role-based access control (`Admin`, `Farm Manager`, `Worker`, `Viewer`); no tracking or telemetry; `config.ini` git-ignored; parameterised SQL prevents injection |
| Do no harm / responsible design | Only farm operations data is stored; input validation prevents bad data; confirmation before deleting; guards against deleting last Admin |
| Accessibility & usability | Keyboard navigation, labelled fields, tooltips, clear focus outline, high-contrast text, search everywhere |
| SDG relevance | SDG 2 (Zero Hunger), SDG 12 (Responsible Consumption and Production), SDG 13 (Climate Action) |

Known limitations: desktop-only interface, English UI language currently implemented.
