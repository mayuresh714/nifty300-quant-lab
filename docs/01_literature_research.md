# Nifty 300 Systematic Trading Strategy — Research & Literature Documentation (Step 1)

> **उद्देश (Step 1):** कोणतीही ट्रेडिंग स्ट्रॅटेजी प्रत्यक्ष पैशांवर (किंवा पुढील ऑटोमेशनवर) नेण्यापूर्वी **सिद्धांत (academic theory)**, **अनुभवाधारित पुरावे (empirical papers)**, **पुस्तके (books)** आणि **आपला 5 वर्षांचा Nifty 300 डेटा (Dec 2021 – Dec 2026)** यांचे एकच पक्के, संदर्भित (verified) डॉक्युमेंटेशन तयार करणे.
>
> **संबद्ध इंटरअॅक्टिव्ह डेटा:** [Nifty 300 Strategy Explorer](file:///home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/8b0d0248-01a9-4949-a66e-d17a8cc907b5/nifty300_strategy_explorer.html)

---

## 1. या संभाषणातील 3 मुख्य स्ट्रॅटेजी कल्पना (Research Scope)

1. **Time-to-Profit (`+5%` किती दिवसांत?):** कोणत्याही यादृच्छिक (random) दिवशी स्टॉक घेतल्यास `+5%` नफा मिळायला किती दिवस लागतात आणि किती ड्रॉडाऊन (dip) सहन करावा लागतो?
2. **Optimal `(P%, Q दिवस)` आणि ₹100 चे गणित:** भारतीय डिलिव्हरी खर्च (~0.30% RT) वजा केल्यानंतर दरमहा सातत्यपूर्ण नफा देणारे सर्वोत्तम `P` (टार्गेट %) आणि `Q` (कमाल प्रतीक्षा दिवस) कोणते?
3. **Simultaneous Long + Short + Fixed Stop-Loss (`S%`):** एकाच किमतीला Buy आणि Short करून दोन्हीकडे `S%` स्टॉप-लॉस ठेवल्यास (अर्थात Long Volatility / Straddle सारखी रचना) कधी फायदा होतो आणि कधी व्हिपसॉ (double stop-out) होतो?

---

## 2. सिद्धांताचा आपल्या Nifty 300 निकालांशी थेट संबंध (Theory ↔ Data Matrix)

| आपला Nifty 300 अनुभवजन्य निष्कर्ष (5Y डेटा) | नेमका रिसर्च पेपर / सिद्धांत जो याचे कारण सांगतो |
|---|---|
| `P=+1%, Q=2d` मध्ये **69% win rate** असूनही दरमहा **-₹3.59 तोटा** (0.30% खर्चामुळे) | **Novy-Marx & Velikov (2016)** — उच्च टर्नओव्हर (high-turnover) असलेल्या छोट्या सिग्नल्सना व्यवहार खर्च पूर्णपणे गिळंकृत करतो. |
| लहान कालावधी (`1–3d`) पेक्षा मध्यम कालावधी (`Q=20–60d`) चांगला (`+₹1.33–1.93/mo`) | **Jegadeesh (1990)** व **Jegadeesh & Titman (1993)** — शॉर्ट-टर्मला mean-reversion/reversal असते, तर 1–12 महिन्यांच्या कालावधीत **momentum** चालते. |
| भारतीय मार्केटमध्ये `APARINDS`, `TDPOWERSYS`, `GVT&D` मध्ये सातत्यपूर्ण जोरदार ट्रेंड | **Agarwalla, Jacob & Varma (2013/2014, IIMA)** — 1994–2014 मध्ये भारतीय मार्केटमध्ये Momentum फॅक्टरचा सरासरी वार्षिक परतावा **21.9%** होता (मार्केट रिस्क प्रीमियम 11.5% पेक्षा जवळपास दुप्पट!). |
| `Train (3.5Y)` मधील 81.7% हिट रेट `Test (1.5Y)` मध्ये 72.3% वर घसरला (`r = 0.299`) | **Bailey et al. (2014)** & **Harvey, Liu & Zhu (2016)** — शेकडो स्टॉक्स आणि `(P, Q)` जोड्या तपासल्यास **backtest overfitting** व **multiple testing bias** होतो. |
| सुमारे **7.5%–11.9%** वेळा सकाळच्या गॅप-ओपनमुळे स्टॉप-लॉस ओलांडून स्लिपेज होते | **Arratia & Dorador (2019)** — ओव्हरनाइट गॅप्स (overnight gaps) आणि फ्लॅश क्रॅश असूनही स्टॉप-लॉसचे नेमके फायदे-तोटे काय होतात याचा गणितीय अभ्यास. |
| **Bollinger Squeeze + Volume Spike (>1.8×)** वर डबल स्टॉप व्हिपसॉ घटून PF > 1 झाला | **Toby Crabel (1990)** (NR7/contraction) आणि **John Bollinger (2001)** (BB Squeeze → volatility expansion). |
| **Big Down Day (`≤ -4%`)** नंतर डबल स्टॉप व्हिपसॉ **57.7%** वर गेला | **Jegadeesh (1990)** — मोठ्या पडझडीनंतर शॉर्ट-टर्म बाउन्स/reversal होतो, त्यामुळे पॅनिक दिवशी Long+Short डबल स्टॉप मारते. |
| आजच्या Top 300 यादीवर बॅकटेस्ट केल्यामुळे निकाल जास्त सकारात्मक दिसू शकतात | **Elton, Gruber & Blake (1996)** — **Survivorship Bias** (बुडालेल्या/बाहेर पडलेल्या कंपन्या यादीत नसल्याने परतावा फुगून दिसतो). |

---

## 3. निवडक पुस्तके (Foundational Books — वाचन क्रमानुसार)

| # | पुस्तक (Book Title) | लेखक (Author) | प्रकाशक / वर्ष / ISBN | या प्रोजेक्टसाठी नेमके काय शिकाल? |
|---:|---|---|---|---|
| 1 | **Quantitative Trading: How to Build Your Own Algorithmic Trading Business (2nd Ed.)** | Ernest P. Chan | Wiley, 2021 · `978-1-119-80006-4` | बॅकटेस्टिंगची मूलभूत शिस्त, ट्रान्झॅक्शन कॉस्ट, केली (Kelly) पोझिशन सायझिंग, survivorship bias टाळणे आणि पेपर ट्रेडिंग. ([Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/quantitative-trading-how-to-build-your-own-algorithmic-trading-business-2nd-edition-p-9781119800064)) |
| 2 | **Advances in Financial Machine Learning** | Marcos López de Prado | Wiley, 2018 · `978-1-119-48208-6` | **Triple-Barrier Method** (`+P%` profit-take, `-S%` stop-loss, `Q` दिवसांची वेळ मर्यादा!), **Meta-Labeling** (केवळ चांगल्या सेटअप्सवर ट्रेड करणे), आणि overfitting रोखण्याचे उपाय. ([Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482109)) |
| 3 | **The Evaluation and Optimization of Trading Strategies (2nd Ed.)** | Robert Pardo | Wiley, 2008 · `978-0-470-12801-5` | **Walk-Forward Analysis (WFA)** — एकाच 5Y डेटावर `(P, Q)` फिट करण्याऐवजी रोलिंग Train/Test करून खरी टिकणारी स्ट्रॅटेजी कशी शोधायची. ([Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/the-evaluation-and-optimization-of-trading-strategies-2nd-edition-p-9780470128015)) |
| 4 | **Volatility Trading (2nd Ed.)** | Euan Sinclair | Wiley, 2013 · `978-1-118-34713-3` | आपली **Dual-SL (Long+Short)** स्ट्रॅटेजी ही प्रत्यक्षात **Volatility / Long Straddle** ट्रेड आहे — implied vs realized volatility आणि रिस्क सायझिंग कसे मोजायचे. ([Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/volatility-trading-website-2nd-edition-p-9781118416723)) |
| 5 | **Day Trading with Short Term Price Patterns and Opening Range Breakout** | Toby Crabel | Traders Press, 1990 · `978-0-934380-17-1` | **NR4 / NR7** (narrow range), **Inside Day** आणि volatility contraction नंतर होणारा explosive breakout कधी ओळखायचा. ([Google Books](https://books.google.com/books/about/Day_Trading_with_Short_Term_Price_Patter.html?id=xpgbAAAACAAJ)) |
| 6 | **Bollinger on Bollinger Bands** | John Bollinger | McGraw-Hill, 2001 · `978-0-07-137368-5` | **The Squeeze** (बँड्स अरुंद होणे) + व्हॉल्यूम इंडिकेटर्स वापरून व्हिपसॉ टाळून खरा ब्रेकआउट कसा पकडायचा. ([McGraw-Hill](https://www.mheducation.com/highered/mhp/product/bollinger-bollinger-bands.html)) |

*(अतिरिक्त संदर्भ ग्रंथ: Tim Leung & Xin Li, **Optimal Mean Reversion Trading: Mathematical Analysis and Practical Applications**, World Scientific, 2015, `978-981-4725-91-0` — व्यवहार खर्च व स्टॉप-लॉससह एन्ट्री-एक्झिटचे अचूक गणित!)*

---

## 4. सत्यापित रिसर्च पेपर्स (Verified Research Papers — 12 प्रमुख पेपर्स)

### अ) स्टॉप-लॉस, टेक-प्रॉफिट आणि ट्रिपल-बॅरिअर गणित (Stop-Loss & Barrier Theory)

1. **Kaminski, K. M., & Lo, A. W. (2014).** *"When do stop-loss rules stop losses?"* — *Journal of Financial Markets*, 18, pp. 234–254. DOI: `10.1016/j.finmar.2013.07.001` · [IDEAS/RePEc](https://ideas.repec.org/a/eee/finmar/v18y2014icp234-254.html)
   - **मुख्य निष्कर्ष:** स्टॉप-लॉस नियम सर्वच मार्केटमध्ये फायदा देत नाहीत. **मोमेंटम/ट्रेंडिंग** मार्केटमध्ये आणि मोठ्या कालावधीवर ते नुकसान कमी करून परतावा वाढवतात, पण **mean-reverting** (चॉपी) मार्केटमध्ये ते वारंवार व्हिपसॉ देऊन परतावा कमी करतात.
2. **Arratia, A., & Dorador, A. (2019).** *"On the efficacy of stop-loss rules in the presence of overnight gaps."* — *Quantitative Finance*, 19(11), pp. 1857–1873. DOI: `10.1080/14697688.2019.1605188` · [Taylor & Francis](https://www.tandfonline.com/doi/abs/10.1080/14697688.2019.1605188)
   - **मुख्य निष्कर्ष:** ओव्हरनाइट गॅप-डाऊन/गॅप-अप आणि फ्लॅश क्रॅश असतानाही **simple fixed-percentage stop-loss** हे रिस्क-अॅडजस्टेड दृष्टीने सर्वात प्रभावी नियमांपैकी एक ठरले — वाढत्या मार्केटमध्ये risk-adjusted return सुधारते आणि पडत्या मार्केटमध्ये तोटा मर्यादित ठेवते.
3. **Leung, T., & Li, X. (2015).** *"Optimal Mean Reversion Trading with Transaction Costs and Stop-Loss Exit."* — *International Journal of Theoretical and Applied Finance*, 18(3), 1550020. (`arXiv:1411.5062`) · [arXiv](https://arxiv.org/abs/1411.5062)
   - **मुख्य निष्कर्ष:** व्यवहार खर्च (`c`) आणि स्टॉप-लॉस (`S`) लक्षात घेऊन सर्वोत्तम एन्ट्री-एक्झिट गणितीयदृष्ट्या काढता येते. एक महत्त्वाचा नियम: **स्टॉप-लॉसची मर्यादा वाढवली की ऑप्टिमल टेक-प्रॉफिट लेव्हल खाली येते** — म्हणजे `P`, `S`, आणि खर्च एकमेकांपासून स्वतंत्र नाहीत!
4. **Optimal Trading with a Trailing Stop (2019).** — `arXiv:1701.03960v2` · [arXiv](https://arxiv.org/html/1701.03960v2)
   - **मुख्य निष्कर्ष:** फिक्स्ड स्टॉप-लॉस विरुद्ध ट्रेलिंग स्टॉप-लॉसचे गणितीय विश्लेषण (double optimal stopping problem) — आपल्या Dual-SL स्ट्रॅटेजीमध्ये एका बाजूचा स्टॉप लागल्यावर दुसऱ्या जिंकणाऱ्या लेगवर **trailing stop** वापरण्याची दिशा यातून मिळते.
5. **Supervised Autoencoder MLP for Financial Time Series Forecasting (2024).** — `arXiv:2404.01866v2` · [arXiv](https://arxiv.org/html/2404.01866v2)
   - **मुख्य निष्कर्ष:** केवळ `t+Q` दिवसाच्या क्लोज किमतीऐवजी **Triple-Barrier Labeling** (आधी `P%` हिट होते, की `S%`, की `Q` दिवस संपतात?) वापरणे ट्रेडिंगच्या खऱ्या नफा-तोट्याशी अधिक सुसंगत आहे.
6. **Supervised Autoencoders with Fractionally Differentiated Features (2024).** — `arXiv:2411.12753v2` · [arXiv](https://arxiv.org/html/2411.12753v2)
   - **मुख्य निष्कर्ष:** सममित (symmetric) बॅरिअर `S_t·(1+λ)` आणि `S_t·(1-λ)` मध्ये अयोग्य सिग्नल किंवा वेळ संपल्यास होणारा परतावा कसा मोजायचा याचे स्पष्ट फ्रेमवर्क.

### ब) रिव्हर्सल विरुद्ध मोमेंटम आणि भारतीय मार्केट (Reversal, Momentum & India)

7. **Jegadeesh, N. (1990).** *"Evidence of Predictable Behavior of Security Returns."* — *The Journal of Finance*, 45(3), pp. 881–898. · [IDEAS/RePEc](https://ideas.repec.org/a/bla/jfinan/v45y1990i3p881-98.html)
   - **मुख्य निष्कर्ष:** अल्प कालावधीत (short-term) स्टॉक रिटर्न्समध्ये नकारात्मक सहसंबंध (reversal) आढळतो — मोठ्या घसरणीनंतर लगेच बाउन्स येतो (म्हणूनच आपल्या बॅकटेस्टमध्ये `-4%` दिवशी व्हिपसॉ **57.7%** झाला!).
8. **Jegadeesh, N., & Titman, S. (1993).** *"Returns to Buying Winners and Selling Losers: Implications for Stock Market Efficiency."* — *The Journal of Finance*, 48(1), pp. 65–91. · [IDEAS/RePEc](https://ideas.repec.org/a/bla/jfinan/v48y1993i1p65-91.html)
   - **मुख्य निष्कर्ष:** 3 ते 12 महिन्यांच्या कालावधीत आधीचे विजेते स्टॉक्स पुढेही चांगला परतावा देतात (momentum effect).
9. **Moskowitz, T. J., Ooi, Y. H., & Pedersen, L. H. (2012).** *"Time series momentum."* — *Journal of Financial Economics*, 104(2), pp. 228–250. · [IDEAS/RePEc](https://ideas.repec.org/a/eee/jfinec/v104y2012i2p228-250.html)
   - **मुख्य निष्कर्ष:** इतर स्टॉक्सशी तुलना न करता एकाच अॅसेटचा स्वतःचा मागील ट्रेंड पुढील 1–12 महिन्यांचा ट्रेंड दाखवतो — `Q = 30–60d` आणि Long+Short मधून `S=5%, 60d` पॉझिटिव्ह येण्यामागे हेच तत्त्व आहे.
10. **Agarwalla, S. K., Jacob, J., & Varma, J. R. (2013, rev. 2014).** *"Four Factor Model in Indian Equities Market."* — *IIM Ahmedabad Working Paper No. 2013-09-05*. · [IIMA](https://www.iima.ac.in/publication/four-factor-model-indian-equities-market) | [Data Library](https://faculty.iima.ac.in/iffm/legacy/)
    - **मुख्य निष्कर्ष:** भारतीय इक्विटी मार्केट (1994–2014, survivability-bias सुधारनेसह) मध्ये **Momentum factor = 21.9%/वर्ष**, Value (HML) = 15.3%/वर्ष, Market (MRP) = 11.5%/वर्ष आणि Size (SMB) ≈ 0%. *(हे भारतीय मार्केटसाठी सर्वात विश्वसनीय संदर्भ मॉडेल आहे.)*

### क) खर्च, बॅकटेस्ट ओव्हरफिटिंग आणि बायसेस (Costs, Overfitting & Bias Control)

11. **Novy-Marx, R., & Velikov, M. (2016).** *"A Taxonomy of Anomalies and Their Trading Costs."* — *The Review of Financial Studies*, 29(1), pp. 104–147. · [Oxford Academic](https://academic.oup.com/rfs/article/29/1/104/1844518) | [NBER WP 20721](https://www.nber.org/papers/w20721)
    - **मुख्य निष्कर्ष:** व्यवहार खर्च वजा केल्यानंतर अतिशय उच्च टर्नओव्हरच्या (short-horizon) जवळपास सर्वच स्ट्रॅटेजीजचा नफा संपतो. **खर्च कमी करणारे नियम** (जसे की `P ≥ 3%`, `Q ≥ 20d`) वापरल्यास निव्वळ नफा वाचतो.
12. **Bailey, D. H., Borwein, J. M., López de Prado, M., & Zhu, Q. J. (2014).** *"Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance."* — *Notices of the American Mathematical Society*, 61(5), pp. 458–471. · [PDF](https://carmamaths.org/jon/backtest.pdf)
    - **मुख्य निष्कर्ष:** एकाच ऐतिहासिक डेटावर जितके जास्त `(P, Q, Stock)` कॉम्बिनेशन्स तपासाल, तितके "चुकीचे विजेते" सापडण्याची शक्यता वाढते जे भविष्यात (live मध्ये) तोटा देतात.
13. **Harvey, C. R., Liu, Y., & Zhu, H. (2016).** *"… and the Cross-Section of Expected Returns."* — *The Review of Financial Studies*, 29(1), pp. 5–68. DOI: `10.1093/rfs/hhv059` · [Oxford Academic](https://doi.org/10.1093/rfs/hhv059)
    - **मुख्य निष्कर्ष:** अनेक टेस्ट्स एकत्र केल्यास साधा `t-stat > 2.0` पुरेसा नसतो — **multiple testing** साठी कडक मर्यादा (`t > 3.0`) आवश्यक आहे.
14. **Elton, E. J., Gruber, M. J., & Blake, C. R. (1996).** *"Survivorship Bias and Mutual Fund Performance."* — *The Review of Financial Studies*, 9(4), pp. 1097–1120. · [IDEAS/RePEc](https://ideas.repec.org/a/oup/rfinst/v9y1996i4p1097-1120.html)
    - **मुख्य निष्कर्ष:** फक्त आज टिकलेल्या/टॉप असलेल्या कंपन्यांवर (आजचे Nifty 300) बॅकटेस्ट केल्यास कामगिरी प्रत्यक्षापेक्षा जास्त चांगली दिसते.

---

## 5. आपले मानक गणितीय फ्रेमवर्क (Formal Model Specification)

पुढील सर्व कोडिंग व बॅकटेस्टिंगसाठी खालील समीकरणे प्रमाण मानली जातील:

### 5.1 Triple-Barrier Trade (`P`, `S`, `Q`)
प्रत्येक एन्ट्री दिवस $t$ साठी एन्ट्री किंमत $E = \text{Close}_t$:
- **Profit Barrier (वरची मर्यादा):** $U = E \cdot (1 + P/100)$
- **Stop-Loss Barrier (खालची मर्यादा):** $L = E \cdot (1 - S/100)$
- **Time Barrier (वेळ मर्यादा):** $t + Q$ ट्रेडिंग दिवस

जे बॅरिअर **प्रथम** स्पर्श होईल त्यानुसार ट्रेड बंद होईल. **अंदाजित निव्वळ नफा (Expected Net Value per Trade):**
$$\mathbb{E}[R_{\text{net}}] = p_{\text{win}} \cdot P - p_{\text{stop}} \cdot S + p_{\text{time}} \cdot \bar{R}_{\text{timeout}} - C_{\text{RT}}$$
येथे भारतीय NSE डिलिव्हरीसाठी $C_{\text{RT}} \approx 0.30\%$ (STT, स्टॅम्प ड्युटी, एक्सचेंज, GST, DP चार्जेस) आणि Futures/MIS साठी दोन्ही लेग मिळून $C_{\text{2legs}} \approx 0.20\%$.

### 5.2 Constant Pot vs. Rolling Daily Capital (`M = ₹100`)
- **Single Pot (`M = ₹100`):** महिन्याला ट्रेड संख्या $\approx \frac{21}{\bar{H}}$ (येथे $\bar{H}$ = सरासरी होल्डिंग दिवस).
- **Daily Rolling SIP (दररोज `₹100` नवीन गुंतवणूक):** लागणारे प्रत्यक्ष खेळते भांडवल $= \bar{H} \times ₹100$. (उदा. $\bar{H} = 16$ दिवस असल्यास किमान **₹1,600** कॅपिटल लॉक होते!)

### 5.3 Simultaneous Long + Short + Fixed SL (`S%`) Payoff
एकाच $E$ वर एक Long आणि एक Short ट्रेड (प्रत्येकाचा SL = $S\%$):
- **Trend Win (एकच SL लागून पुढे पळणे):** नेट नफा $= |\Delta_{\text{move}}| - 2S\% - C_{\text{2legs}}$ *(ब्रेक-इव्हन: $|\Delta_{\text{move}}| > 2S\% + C_{\text{2legs}}$)*
- **Double Stop Whipsaw (दोन्ही SL लागणे):** कमाल अपेक्षित तोटा $\approx -2S\% - C_{\text{2legs}}$ *(ओव्हरनाइट गॅप असल्यास अधिक स्लिपेज)*

---

## 6. पुढील पायऱ्यांचा रोडमॅप (Master Research Roadmap)

```mermaid
flowchart LR
    A["Step 1: Research & Docs (पूर्ण)"] --> B["Step 2: Clean Point-in-Time Data"]
    B --> C["Step 3: Walk-Forward Backtest"]
    C --> D["Step 4: Regime Filter & Meta-Labeling"]
    D --> E["Step 5: Paper Trading (60-90d)"]
    E --> F["Step 6: Live Small-Capital Execution"]
```

- [x] **Step 1 — Literature & Documentation:** 14 सत्यापित पेपर्स, 6 पुस्तके आणि गणितीय मॉडेल तयार.
- [ ] **Step 2 — Survivorship-Free & F&O-Accurate Data:** जर तुम्ही Long+Short वापरणार असाल, तर फक्त **NSE F&O eligible stocks** यादी वेगळी काढणे (कारण कॅश इक्विटीमध्ये ओव्हरनाइट शॉर्ट चालत नाही) आणि शक्य असल्यास डेलिस्ट झालेल्या स्टॉक्सचा विचार करणे.
- [ ] **Step 3 — Proper Walk-Forward Optimization (Pardo, 2008):** 5 वर्षांवर 1× Train/Test ऐवजी रोलिंग खिडक्या (उदा. `2Y Train → 6M Test`) आणि **IIMA Momentum / Nifty 500 benchmark** शी तुलना करणे + **t-stat > 3.0** (Harvey et al., 2016) तपासणे.
- [ ] **Step 4 — Condition / Pattern Filter (López de Prado, 2018):**
  - प्रत्येक दिवशी ट्रेड न करता **Volatility Squeeze (NR7 / BB Width)** + **Volume Spike** + **Market Regime (Nifty > 200 DMA)** अशा **Meta-Labeling** फिल्टर्ससह रिपीट बॅकटेस्ट.
  - Double-SL चे रूपांतर **NSE Options Long Straddle** किंवा **Single-Leg + Trailing Stop** मध्ये करून तुलना करणे.
- [ ] **Step 5 — Paper Trading (किमान 2–3 महिने):** खऱ्या ऑर्डर्सशिवाय दररोजचे GTT fills, गॅप स्लिपेज आणि चार्जेसची नोंद ठेवणे.

---

## 7. सुचवलेला 4-आठवड्यांचा वाचन क्रम (Practical Reading Plan)

1. **आठवडा 1 (फाउंडेशन व बॅकटेस्टिंग चुका):** Ernest Chan (*Quantitative Trading*) + **Bailey et al. (2014)** PDF.
2. **आठवडा 2 (टेक्निकल व्होलॅटिलिटी आणि ब्रेकआउट्स):** Toby Crabel (NR4/NR7) + John Bollinger (फक्त *Chapter 15–16: The Squeeze*) + **Jegadeesh & Titman (1993)**.
3. **आठवडा 3 (भारतीय मार्केट आणि खर्च):** **Agarwalla, Jacob & Varma (IIMA)** + **Novy-Marx & Velikov (2016)** + **Kaminski & Lo (2014)**.
4. **आठवडा 4 (ॲडव्हान्स सिस्टीम डिझाइन):** Marcos López de Prado (*Ch. 3 Triple-Barrier & Meta-Labeling, Ch. 11 Backtest Dangers*) + Robert Pardo (*Walk-Forward Analysis*) + Euan Sinclair (*Volatility Trading* — Long+Short/Straddle साठी).

---

*टीप: हे डॉक्युमेंट केवळ शैक्षणिक आणि रिसर्चच्या उद्देशाने (Step 1) तयार केले आहे; ही गुंतवणुकीचा सल्ला (investment advice) नाही.*
