# External review of Research EZ (2026-12-03)

Source: an external AI's answer to the review prompt of the project dossier
(`Claude outputs/Research_EZ_project_dossier_2026-12-03.pdf`, not in the repository), pasted by Hân on
2026-12-03. Part 1 below is our check of its claims against the code and a read-only copy of
`research_gap.db` (same day). Part 2 is the answer, verbatim. The changes we take from it are logged in
`docs/feedback_backlog.md` as FB-10 to FB-19.

## Part 1. Check against the code and the database

| Claim of the review | Verdict | What the code / data say |
|---|---|---|
| 4 of 8 papers were extracted with old prompts (not 3, as the dossier said) | **Correct** (the dossier was wrong) | `run_info.prompt_version`: AbouShouk_2025 v4.1; Bui_2025, Chauhan_2025, Hu_2025 v4.2; the other 4 v5.0. |
| "10 days left" | Taken from Hân's input to the prompt | Not something the code can confirm. |
| Mediation and moderation rows are "discarded" (38 of 117, 32.5%) | **Partly right, overstated** | They stay in the graph tests and in the Map evidence card ("mediated" section, `core/evidence.py`), and the moderator-coverage rule 2c and the research-model suggestions read them. But every gap finder that compares pairs uses `counted_tests()` = direct rows only, so the agent's answer about enjoyment → intention never saw the mediated path (AbouShouk_2025) or the moderations (Foroughi_2025). The real loss is in the gap step, not in storage. |
| 33 of 117 rows (28%) silently dropped because variables are "suggested" | Correct (from the dossier) | `gaps.load_inputs()["skipped"]` = 33 rows, all of the barrier variables and Risk aversion. |
| Only 3 of the 5 replicated pairs are genuine; 2 are normalization artifacts | **Correct, and if anything too mild** | PEU → BI (effort expectancy = PEU) and Trust → BI (use vs. recommend) are artifacts. PU → BI also relies on performance expectancy = PU, and Consumer Innovativeness → BI on personal = consumer innovativeness, so 4 of the 5 rest on a cross-theory or near-synonym mapping. |
| Gap 3's research question contradicts the library (Foroughi_2025 tested hedonic motivation → intention moderated by personal innovativeness) | Correct | Foroughi_2025 H5 (direct, +) and H8e (moderation by personal innovativeness, ns). The card writer is only checked for citations (`core/agent.py::check_draft`), not for X / Y consistency. |
| Bui_2025 "0/9 verified" | Literally true, misleading | 0 VERIFIED, 6 PAGE_FIXED (right sentence, other page), 3 UNVERIFIED. |
| Author-stated link rate 6 / 63 | Correct | 57 `unlinked`, 6 `not_checked`. |
| Type 4 (method gaps) not implemented; rule 2c can only find moderators already tested | Correct | `GAP_TYPES` has no 4; `find_moderator_coverage` needs M on ≥ 2 outcomes of X. |
| Research-model edges are "?" because a direction needs unanimous signs | Correct | `core/research_model.py::direction()`. |
| 621 tests mock the LLM, so they say nothing about accuracy | Correct about the tests | The real-LLM checks are the eval harness runs (`eval/run_eval.py`) and single re-runs; none with v5 on the tourism papers. |
| Time Machine is not meaningful on this library (2021–2025, mostly 2024–2025) | Correct | Paper years in the DB: one 2021, the rest 2024–2025; all 8 analyzed papers are 2025. |
| NotebookLM was renamed Gemini Notebook in July 2026 | Verified | Google announcement, 16 Jul 2026 (blog.google, workspaceupdates.googleblog.com). |
| Tan & D'Souza 2026, arXiv:2602.10881 (near-zero reliability on full meta-analytic tuples) | Verified (abstract only) | arxiv.org/abs/2602.10881; the full text was not read. |
| Tool prices and feature details in sections 1–2 | Not checked | Taken as given; check the vendor page before quoting a price in the report. |
| "Freeze the three UI languages" | Conflicts with a project rule | Rule: every UI text in VI / EN / zh-TW. Hân's decision. |
| "Exception-only review" (verified rows need no click) | Changes a design rule | Today only `approved = 1` rows are used. Hân's decision (FB-11). |

## Part 2. The answer, verbatim

## 1. Market and Research Map (Late 2026)

**Facts** (verified via public product pages, 2026 reviews, and published papers; unverified items are flagged explicitly):

### Commercial & Open-Source Literature-Review Tools

| Tool | Working Unit | Structured Extraction? | Claims Gap Finding & How? | Public Pricing (Late 2026) | Source |
| --- | --- | --- | --- | --- | --- |
| **Elicit** | Paper (table row per study) + multi-paper reports | Yes — up to 2 cols (Basic), 20 (Pro), 30 (Scale), 40 (Enterprise), incl. tables/figures, sentence-level quotes, PRISMA screening | Indirect — synthesizes up to 135–200 sources into narrative reports; no deterministic construct-graph gap finder | Basic Free; Academic: Plus $11/mo, Pro $39/mo, Scale $89/mo (annual); Industry: Pro $49/mo, Collab/Scale $229/mo (annual); Enterprise custom | [Elicit Pricing](https://elicit.com/pricing), [Elicit SLR](https://elicit.com/solutions/systematic-review), [Activepieces](https://www.activepieces.com/blog/elicit-pricing-2026-plans-costs-and-usage-limits), [AIToolsBakery](https://aitoolsbakery.com/blog/research-rabbit-review/) |
| **Consensus** | Claim (yes/no Consensus Meter across top ~20 studies) + paper tables | Yes — launched "Extract data" (Nov 2026) for custom tables (sample size, design, outcomes) with source quotes & CSV export | Indirect — Consensus Meter flags contested vs. settled evidence; Deep Search synthesizes up to 50 papers | Free ($0, 3 Deep Searches/mo); Pro $12/mo annual ($20 monthly); Deep $45/mo annual ($65 monthly) | [Consensus Pricing](https://consensus.app/pricing/), [Consensus Changelog](https://help.consensus.app/en/articles/11954907-consensus-product-changelog), [Activepieces](https://www.activepieces.com/blog/consensus-ai-pricing-plans-and-costs-2026-guide) |
| **SciSpace** | Paper (extraction tables + agent workflows) | Yes — full-text extraction tables (dataset, method, limitations) with page-level citations on uploaded PDFs | Yes — explicit "Research Gap Finder" agent scanning papers for knowledge, methodological, and population gaps, limitations, and inconsistencies (LLM-driven, not deterministic graph rules) | Basic Free (100 Agent credits/mo); Premium $12/mo annual ($20 monthly, 1,200 credits); Advanced up to $200/mo; API separate ($5 free credits) | [SciSpace Gap Finder](https://scispace.com/agents/research-gap-finder-a6t52bho), [Activepieces](https://www.activepieces.com/blog/scispace-pricing-2026-plans-credits-and-costs), [SciSpace API Guide](https://scispace.com/guides/semantic-scholar-api) |
| **scite** | Citation statement ("Smart Citations": supporting / contrasting / mentioning across 1.6B+ citations) | Citation polarity only; no variable-level $X \to Y$ schema | Indirect — contrasting citations and Assistant Q&A surface disputed claims | 7-day trial; Basic $12/mo annual; Pro $40/mo annual; Enterprise custom | [Scite Pricing](https://scite.ai/pricing), [Business Science Daily](https://businesssciencedaily.com/ai-tools-for-research/) |
| **Semantic Scholar** | Paper & citation graph | No (metadata, TLDR summaries, citation links) | No | Free (web + API key at 1 RPS intro limit) | [S2 API](https://www.semanticscholar.org/product/api), [SciSpace S2 Guide](https://scispace.com/guides/semantic-scholar-api) |
| **Undermind** | Paper (iterative deep citation-trail search over Semantic Scholar's ~200M index) | No relational tables — returns match-scored paper lists and narrative reports | Indirect — narrative synthesis of what is/isn't covered; explicitly non-reproducible for PRISMA | Free ($0, standard limits); Academic Pro $16/mo annual; Team $15/user/mo annual; Industry/monthly unverified (behind checkout toggle) | [AI Academy](https://academy.techpresso.co/reviews/is-undermind-worth-it), [CASRAI](https://casrai.org/guides/undermind-ai) |
| **ResearchRabbit** | Paper & citation network (owned by Litmap Ltd since Oct 2025) | No | No (discovery only) | Free forever (unlimited searches, 50 seeds, 1 project); RR+ $10/mo annual ($12.50 monthly) | [Paperguide](https://paperguide.ai/blog/litmaps-vs-researchrabbit/), [AIToolsBakery](https://aitoolsbakery.com/blog/research-rabbit-review/) |
| **Connected Papers** | Paper (co-citation / bibliographic-coupling graph from 1 seed) | No | No | Free (5 graphs/mo); Academic $6/mo annual ($72/yr); Business $20/mo annual ($240/yr) | [Connected Papers Pricing](https://www.connectedpapers.com/pricing) |
| **Litmaps** | Paper & citation network (with alerts & 2-way Zotero sync) | No | No | Free (2 maps, 20 inputs, 100 papers/map); Pro Education $10/mo annual ($12.50 monthly); Commercial $40/mo annual | [Paperguide](https://paperguide.ai/blog/litmaps-vs-researchrabbit/) |
| **Inciteful** | Paper & citation graph (Paper Discovery + Literature Connector; redirects to `incitefulmed.com/academic/`) | No | Indirect — Literature Connector maps citation bridges between two literatures, not empirical claims | Free (no account required) | [CASRAI](https://casrai.org/guides/inciteful-citation-network-paper-discovery) |
| **Iris.ai** (RSpace / Axion / Neuralith) | Document chunks, tables, figures (pivoted to enterprise R&D platform) | Yes — schema-based multimodal extraction (Axion) and topic modeling (RSpace Analyze) | Indirect via topic modeling / filtering | Paid, demo-gated; Starter/Pro prices **unverified** (not published) | [Iris.ai Blog](https://iris.ai/blog/what-is-iris-ai), [AI Curated](https://aicurated.io/tools/iris/) |
| **Scholarcy** | Paper (extractive summary flashcards + Literature Matrix) | Partial — structured summary cards (methods, findings, limitations) + matrix on Plus; no $X \to Y$ graph | Surfaces author-stated limitations per card; no cross-paper gap rules | Free (1 summary/day or 10 summaries); Plus $9.99/mo | [Scholarcy Pricing](https://www.scholarcy.com/pricing), [CASRAI](https://casrai.org/guides/scholarcy) |
| **Gemini Notebook** (formerly NotebookLM, renamed Jul 2026) | Uploaded source passages (50–600 sources/notebook) | No relational schema or CSV extraction; inline passage citations, study guides, mind maps | Only via ad-hoc RAG chat prompting over uploaded PDFs | Free ($0, 50 sources); bundled in Google AI Plus ($4.99/mo), Pro ($19.99/mo), Ultra ($99.99–$199.99/mo US) | [Business Science Daily](https://businesssciencedaily.com/ai-tools-for-research/), [StudyTexter](https://www.studytexter.com/academic-writing/notebooklm-review) |
| **Covidence** | Paper / study record (screening, RoB, PRISMA) | Yes — manual customizable forms with dual-reviewer reconciliation (not automated LLM $X \to Y$ extraction) | No | Trial (1 review, 500 records); $339/yr single review; $907/yr 3 reviews; Institutional custom | [Paperguide](https://paperguide.ai/blog/covidence-vs-rayyan/), [Research Gold](https://researchgold.org/blog/covidence-vs-rayyan-comparison) |
| **Rayyan** | Paper / abstract (AI active-learning screening) | Limited — AI PICO extraction on Advanced; structured extraction forms only on Business | No | Free (3 reviews, 2 reviewers); Essential $4.99/seat/mo annual; Advanced $8.33/seat/mo annual; Business $41.67/license/mo | [Paperguide SR Software](https://paperguide.ai/blog/systematic-review-software/) |
| **ASReview** (LAB v3) | Paper (title/abstract active-learning screening prioritization) | No | No | Free, open-source (Apache 2.0, self-hosted) | [CASRAI](https://casrai.org/guides/asreview) |
| **NVivo / ATLAS.ti / MAXQDA** | Text passage / qualitative code (CAQDAS; all added AI coding/chat in 2026; ATLAS.ti added MCP) | Qualitative thematic coding, not statistical $X \to Y$ hypothesis/sign extraction | No (researcher interprets coded matrices) | NVivo student from CHF 103.84/yr / €115/yr; ATLAS.ti student $71/6mo or $130/yr (edu $336/yr); MAXQDA paid by region/tier (exact 2026 USD cart prices **unverified**; AI Assist Premium is a paid add-on) | [Skimle](https://skimle.com/blog/ai-for-qualitative-research-2026-new-tools), [SmartInterview](https://smartinterview.ai/blog/qualitative-data-analysis-software), [Qualitati](https://qualitati.com/blog/atlas-ti-pricing-2026), [MAXQDA Pricing](https://www.maxqda.com/pricing) |

### IS Theory/Construct Databases & Academic Research Prototypes

* **TheoryOn** (Li, Larsen & Abbasi, *MIS Quarterly* 2020): Extracts behavioral hypotheses, constructs, and construct relationships (main effects, moderation, mediation) via the BOLT ontology-learning framework and links synonymous constructs across theories to integrate nomological networks. Academic research system; live server uptime in Dec 2026 is **unverified**. ([ResearchGate](https://www.researchgate.net/publication/342944087_TheoryOn_A_Design_Framework_and_System_for_Unlocking_Behavioral_Knowledge_Through_Ontology_Learning), [PDF](https://ahmedabbasi.com/wp-content/uploads/J/Li_TheoryOn_MISQ.pdf))
* **Inter-Nomological Network (INN) & Construct Identity Detector (CID)** (Larsen et al. 2010; Larsen & Bong, *MIS Quarterly* 2016): Maps behavioral constructs and measurement items across studies to detect **jingle fallacies** (same name, different meaning) and **jangle fallacies** (different names, same meaning) using LSA/NLP. Academic project; current web uptime **unverified**. ([MISQ 2016](https://misq.umn.edu/misq/article/40/3/529/1610/A-Tool-for-Addressing-Construct-Identity-in), [Larsen PDF](https://theorizeit.org/assets/papers/Larsen_Developing%20Interfield%20Nomological%20Nets.pdf))
* **metaBUS** (Bosco, Aguinis et al. 2015, 2020): Over 1.1 million manually/semi-automatically curated correlation pairs ($X \leftrightarrow Y$ effect sizes + sample metadata) mapped onto a ~5,000-node hierarchical OB/HR taxonomy in R Shiny for instant meta-analyses. Free academic web platform; full dataset via collaboration. ([APS Observer](https://www.psychologicalscience.org/observer/millions-of-findings-at-your-fingertips), [frankbosco.com](http://www.frankbosco.com/data/CorrelationalEffectSizeBenchmarks.html))
* **Open Research Knowledge Graph (ORKG)**: Open scholarly KG describing papers via structured property triples and generating publishable SOTA comparison tables with human-in-the-loop curation. Free open infrastructure. ([ORKG](https://orkg.org/), [ORKG Comparisons](https://orkg.org/about/15/Comparisons))
* **EmpiriGraph-Psy** (Zhao et al., June 2026, arXiv:2606.08362): Dataset and LLM pipeline extracting variable-level empirical relation graphs from psychology abstracts. Directly relevant finding: **moderation relations and concept hierarchies remain the hardest error modes**. Open-source research prototype. ([arXiv](https://arxiv.org/abs/2606.08362), [OpenReview](https://openreview.net/forum?id=BDdHT76Nx1))
* **Tan & D'Souza (2026)** (*Diagnosing Structural Failures in LLM-Based Evidence Extraction for Meta-Analysis*): Evaluates modern LLMs on schema-constrained meta-analytic association tuples across 5 domains (including social science). Directly relevant finding: **LLMs achieve near-zero reliability on full bound tuples** (suffering role reversals, cross-analysis binding drift, instance compression in dense results, and numeric misattribution), and **downstream aggregation amplifies upstream extraction errors**. ([arXiv:2602.10881](https://arxiv.org/html/2602.10881v1), [CEUR-WS](https://ceur-ws.org/Vol-4240/paper52.pdf))
* **ResearchAgent** (NAACL 2025): Uses an entity co-occurrence knowledge store and citation graph to iteratively generate and review novel research ideas/hypotheses with LLMs. Academic prototype. ([ACL Anthology](https://aclanthology.org/2025.naacl-long.342.pdf))
* **LLMCG** (arXiv:2402.14424, 2024): Extracts causal graphs from ~140K psychology/neuroscience papers to generate hypotheses. Academic prototype. ([arXiv](https://arxiv.org/html/2402.14424v2))
* **Social-Science Causal Claim Extractor** (*Research Synthesis Methods*, March 2025): Fine-tuned text-mining model extracting causal claim sentences from full-text social science papers as a precursor to causal graphs. Academic prototype. ([Cambridge Core](https://www.cambridge.org/core/journals/research-synthesis-methods/article/capturing-causal-claims-a-finetuned-text-mining-model-for-extracting-causal-sentences-from-social-science-papers/E76E6EFB3373DE4FE6D9DCDB56271CEE))

*Dropped / unverified:* No standalone commercial "MASEM helper" SaaS tool could be verified in late 2026; live public hosting of TheoryOn and INN portals could not be verified.

---

## 2. Feature Matrix

Legend: **V** = verified from sources above / attached dossier; **I** = inference from documented product scope; **P** = partial.

| Tool | Discovery | Screening | Per-paper extraction | $X \to Y$ + sign | Quote to PDF page | Construct norm. | Cross-paper synth. | Gap finding | Novelty check | Model / hyp. drafting | Export | Human approval | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Elicit** | Yes (V) | Yes (V) | Yes (V) | No (I) | Sentence/fig (V) | No (I) | Narrative (V) | P (I) | No (I) | No (I) | Yes (V) | P (V) | Free / $11–$229/mo (V) |
| **Consensus** | Yes (V) | P (I) | Yes (V) | P Meter (V) | Quote (V) | No (I) | Yes/No Meter (V) | P (I) | No (I) | No (I) | CSV (V) | No (I) | Free / $12–$65/mo (V) |
| **SciSpace** | Yes (V) | Yes (V) | Yes (V) | No (I) | Yes (V) | No (I) | Narrative (V) | Yes LLM (V) | P (I) | P Design Gen (V) | DOCX/CSV (V) | P (I) | Free / $12–$200/mo (V) |
| **scite** | Yes (V) | No (I) | No (I) | Cite polarity (V) | Cite snippet (V) | No (I) | Cite counts (V) | P (I) | No (I) | No (I) | Yes (I) | No (I) | $12–$40/mo (V) |
| **Semantic Scholar** | Yes (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | API (V) | No (V) | Free (V) |
| **Undermind** | Yes (V) | P scores (V) | No (V) | No (I) | Paper-level (V) | No (I) | Narrative (V) | P (I) | No (I) | No (I) | Report (V) | No (I) | Free / $16/mo acad (V) |
| **ResearchRabbit** | Yes (V) | No (I) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | Bib/CSV (V) | No (V) | Free / $10/mo (V) |
| **Connected Papers** | Yes (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | Bib (I) | No (V) | Free (5/mo) / $6+/mo (V) |
| **Litmaps** | Yes (V) | No (I) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | Bib/CSV (V) | No (V) | Free / $10–$40/mo (V) |
| **Inciteful** | Yes (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | P bridge (V) | No (V) | No (V) | Bib (I) | No (V) | Free (V) |
| **Iris.ai** | Yes (V) | Yes (V) | Yes (V) | No (I) | Traceable (V) | No (I) | Topic/RAG (V) | P (I) | No (I) | No (I) | Yes (I) | P (I) | Paid / Unverified (V) |
| **Scholarcy** | No (I) | P triage (V) | Flashcards (V) | No (V) | P (I) | No (I) | Matrix (V) | Limitations (V) | No (I) | No (I) | Yes (V) | No (I) | Free / $9.99/mo (V) |
| **Gemini Notebook** | P web (V) | No (I) | No (I) | No (I) | Inline cite (V) | No (I) | RAG chat (V) | Ad-hoc LLM (I) | No (I) | Ad-hoc LLM (I) | Notes (I) | No (I) | Free / $4.99–$199/mo (V) |
| **Covidence** | No (V) | Yes (V) | Manual (V) | Manual (I) | Manual PDF (V) | No (I) | Export only (V) | No (V) | No (V) | No (V) | RevMan/CSV (V) | Yes dual (V) | $339+/yr (V) |
| **Rayyan** | No (V) | Yes AI (V) | P (Biz) (V) | No (I) | No (I) | No (I) | No (V) | No (V) | No (V) | No (V) | RIS/CSV (V) | Yes dual (V) | Free / $4.99+/seat/mo (V) |
| **ASReview** | No (V) | Yes AI (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | No (V) | CSV (V) | Yes active (V) | Free OSS (V) |
| **NVivo / ATLAS / MAXQDA** | No (V) | No (I) | Qual codes (V) | No (I) | Yes (V) | Manual (I) | Matrix (V) | No (I) | No (I) | No (I) | Yes (V) | Yes (V) | ~$100–$628+/yr (V/U) |
| **TheoryOn / INN** | P (V) | No (I) | Yes NLP (V) | Yes (V) | P (I) | Yes LSA/CID (V) | Nomological (V) | P (I) | No (I) | No (I) | P (I) | P (I) | Academic / Unverified |
| **metaBUS** | Yes (V) | No (I) | Yes (V) | Corr $r$ (V) | Manual (V) | 5k taxonomy (V) | Meta-analysis (V) | P (I) | No (I) | No (I) | Yes (I) | Trained coders (V) | Free web (V) |
| **ORKG** | Yes (V) | No (I) | Yes (V) | P triples (I) | P (I) | P (I) | SOTA tables (V) | No (I) | No (I) | No (I) | CSV/LaTeX/RDF (V) | Human-in-loop (V) | Free (V) |
| **EmpiriGraph-Psy** | No (V) | No (V) | Yes LLM (V) | Yes (V) | Abstracts (V) | Concept hier. (V) | Graph (V) | No (I) | No (I) | No (I) | Code/Graph (V) | No (I) | OSS prototype (V) |
| **Research EZ** | OpenAlex (V) | Unwired (V) | Yes LLM (V) | Yes (V) | PDF page (V) | Yes LLM+UI (V) | Vote counts (V) | Det. rules (V) | OpenAlex (V) | Yes LLM+DOT (V) | Excel/Word (V) | Yes LangGraph (V) | Free APIs (V)

 |

**Product Analyst Takeaway (Opinion):** Research EZ's whitespace is real *in principle* — almost no commercial tool combines empirical $X \to Y$ extraction with construct normalization and cross-paper model synthesis. However, commercial tools stopped at per-paper tables (Elicit, Consensus, SciSpace) for a reason confirmed by [Tan & D'Souza (2026)](https://arxiv.org/html/2602.10881v1) and [EmpiriGraph-Psy (2026)](https://arxiv.org/abs/2606.08362): **fully automated relational binding + construct normalization + downstream aggregation fails catastrophically on messy academic prose**, especially with free LLMs.

---

## 3. Where the Project Is Wrong

Every critique below separates **Facts from the dossier** (``) from **Reviewer Opinion**.

### a. Is "one tested relationship = the unit, gaps computed from counts" sound?

* **Fact:** Research EZ computes gaps deterministically over counts of direct construct-level $X \to Y$ tests (`+ / - / ns`), throwing out indirect/moderation rows from the main test count and forbidding the LLM from judging theoretical plausibility.


* **Opinion (IS Researcher):** As a *complete* gap-finding engine, this premise is **methodologically broken**, for three reasons:
1. **Vote counting (`+ / - / ns`) has been discredited in management/IS synthesis for 40 years.** Comparing `+` in a 3-variable TAM model against `ns` in a 10-predictor UTAUT2 model with moderators ignores sample size $N$, statistical power, multicollinearity, and model specification. Counting signs manufactures false "conflicts."
2. **Absence of an edge in a graph is not a research gap.** An empty cell in an $X \times Y$ matrix usually means the link is theoretically nonsensical (e.g., `Perceived Enjoyment -> Consumer Innovativeness`), redundant, or simply outside the user's PDF folder.


3. **What it can and cannot find:**
* *Can find (at large, clean scale):* Empirical sign conflicts (if paired with effect sizes/moderators), thinly replicated pairs, single-country dominance, and missing moderators on already-replicated paths.
* *Can NEVER find by edge-counting:*
* **Theoretical gaps:** Competing explanatory logics explaining the *same* positive edge (e.g., why Trust raises Intention — cognitive calculus vs. affective heuristics), or why an imported theory breaks down in a new phenomenon (e.g., GenAI agency violating TAM's passive-tool assumptions).
* **Mechanism gaps (why $X \to Y$ happens):** Because your graph drops mediation rows from main counts and only counts direct $X \to Y$ cells, it cannot diagnose "the literature knows $X \to Y$ holds, but has never opened the black box."


* **Boundary-condition gaps:** Your rule 2c only fires if moderator $M$ is already tested on $\ge 2$ outcomes of $X$. It can never identify an *unstudied* boundary condition (e.g., trip complexity, paid vs. free GenAI, high-stakes vs. leisure travel).


* **Methodological gaps:** Every single paper in your 8-paper corpus is a cross-sectional self-report survey using PLS-SEM — screaming *common method bias, intention-behavior gap (no actual usage), and zero longitudinal/experimental causal evidence*. Your count rules returned **zero** method gaps (Type 4 isn't even implemented)!


* **Contextual & Practice gaps:** Requires paper-level attributes (sample type, platform, year of data collection, actual behavioral outcome vs. self-report), not edge counts.







### b. Can count-based gap rules work on 8 papers (53 pairs, only 5 seen in $\ge 2$ papers)?

* **Fact:** Out of 53 distinct $X \to Y$ pairs across 33 constructs, only 5 pairs appear in $\ge 2$ papers. Even worse, 2 of those 5 are **normalization artifacts** (PEU $\to$ BI merges TAM PEU with UTAUT2 Effort Expectancy; Trust $\to$ BI merges intention-to-use with willingness-to-recommend). Only **3 genuine replicated pairs** exist in the entire graph. Rules 2a, 2c, 3, and 5 all returned **0 candidates**.


* **Opinion (IS Researcher + ML Engineer):** **No — at $N = 8$, count-based gap rules are mathematically guaranteed to emit noise.**
* **Minimum corpus for count-based rules:** To get meaningful density over a behavioral domain, you need at least **30–50 topically homogeneous papers** testing overlapping nomological networks (for context, metaBUS required thousands of papers and a 5,000-node curated taxonomy to make aggregate queries useful — [APS Observer](https://www.psychologicalscience.org/observer/millions-of-findings-at-your-fingertips)). Even at 20 papers (your full loaded library), if they span 6 different theories (TAM, TPB, UTAUT2, S-O-R, Cognitive Appraisal, Innovation Resistance), the $X \times Y$ matrix remains $>90\%$ sparse.


* **What actually works at $N = 8$ to $20$:** Stop pretending 8–20 papers are a meta-analytic graph. At this scale, the valid unit of gap analysis is **structured cross-paper synthesis over paper-level & path-level matrices**: (1) **author-stated future research & limitations** (clustered and grounded to exact pages), (2) **method/context/outcome distribution audits** (e.g., "8/8 papers are cross-sectional PLS-SEM measuring intention, 0 measure actual behavior or run experiments"), and (3) **thin-evidence & mechanism mapping** around a user's focal $X \to Y$ path (showing direct, mediated, and moderated evidence side-by-side).



### c. Are the 3 approved gaps (Section 7.6) real research gaps?

* **Fact:** User asked: *"are there any gaps about enjoyment and intention to use?"* The system produced — and the user approved — three cards, all flagged `partly_done` by the critic:


1. `mixed results: PEU -> BI` (2 papers: 1 `+`, 1 `ns` from UTAUT2 Effort Expectancy).
2. `theory conflict: PEU -> BI` (same 2 papers, same pair).
3. `common_untested: Perceived Enjoyment -> Consumer Innovativeness` — for which the LLM wrote the RQ *"Does perceived enjoyment directly affect behavioral intention to use AI chatbots, and does consumer innovativeness moderate this relationship?"*




* **Opinion (PhD Supervisor):** **None of the three is a defensible PhD research gap. If a PhD student brought these to a committee meeting, they would be sent back to square one.**
* **Gap 1 is an artifact and off-topic:** It doesn't even answer the question about enjoyment. Calling 1 `+` (TAM) vs. 1 `ns` (UTAUT2) a "mixed-results gap" is embarrassing — Venkatesh et al. established decades ago that Effort Expectancy often becomes non-significant once experience or competing UTAUT2 predictors are controlled.
* **Gap 2 is a duplicate of Gap 1**, proving your deduplication/ranking is broken.
* **Gap 3 is a catastrophic failure of your core safety claim:** First, the deterministic rule proposed an absurd causal direction (`Enjoyment -> Consumer Innovativeness`, treating a stable personality trait as an outcome of enjoying a chatbot). Second, **the Card Writer LLM violated your own architecture by fabricating a completely different RQ** (`enjoyment -> intention, moderated by innovativeness`) that does not match the stored edge *and* is **factually false inside your own 8-paper library**, because Foroughi_2025 already tested `hedonic motivation -> intention` moderated by `personal innovativeness`!


* **What a good supervisor would actually answer using only these 8 papers:**
> "Right now you only have **thin, fragmented evidence** on enjoyment $\to$ intention in GenAI tourism: one direct test using UTAUT2's *hedonic motivation* (Foroughi_2025, positive, negatively moderated by risk aversion and also tested with personal innovativeness) and one indirect path via *attitude* (AbouShouk_2025: enjoyment $\to$ attitude $\to$ intention). Notice two real patterns across all 8 papers: first, **nobody has tested how enjoyment interacts with the innovation-resistance barriers or trust** (Seyfi_2025, Seyfi_2025_2), even though emotional enjoyment and perceived risk/barriers compete in travel planning; second, **all 8 studies measure self-reported intention via cross-sectional PLS-SEM** — nobody tests whether enjoyment drives *actual* delegation/usage or repeats across trip stages. Before calling any of this a 'field gap', search outside these 8 papers — hedonic motivation $\to$ intention is heavily studied in general chatbot adoption."
> 
> 





### d. Variable normalization: merging outcomes and cross-theory mappings

* **Fact:** `Behavioral Intention` merges `intention to use`, `purchase intention`, `recommendation intentions`, and `willingness to recommend`. `Customer Type` merges `customer type (hotel vs. agency)` and `generation (Gen Z ... Boomers)`. TAM's `Perceived Ease of Use` / `Perceived Usefulness` / `Perceived Enjoyment` are silently merged with UTAUT2's `Effort Expectancy` / `Performance Expectancy` / `Hedonic Motivation` without flagging.


* **Opinion (IS Researcher):**
* **Merging use intention, purchase intention, and recommendation intention is unacceptable in top IS/tourism journals.** That is a textbook **jingle fallacy** ([Larsen & Bong, 2016](https://misq.umn.edu/misq/article/40/3/529/1610/A-Tool-for-Addressing-Construct-Identity-in)): trying a free AI trip planner (`intention to use`), paying money (`purchase intention`), and staking social reputation by endorsing it (`word-of-mouth / recommendation intention`) have distinct theoretical antecedents and risk profiles. In your corpus, merging them manufactured a fake replication for `Trust -> Behavioral Intention` (Seyfi_2025 tested *use*, Seyfi_2025_2 tested *willingness to recommend*). Keep them as **separate constructs** (`Adoption/Use Intention`, `Purchase Intention`, `Recommendation/WOM Intention`) that may share a **higher-order family** (`Behavioral Outcomes`) only when the user explicitly toggles family-level roll-up.


* **Merging `Customer Type` and `Generation` is a plain bug** — zero theoretical overlap.
* **Cross-theory mappings (UTAUT2 Effort Expectancy $\leftrightarrow$ TAM Perceived Ease of Use): NEVER automatic, NEVER forbidden — they MUST be explicitly flagged as `cross_theory_alias` (or linked at the family level, not collapsed at the construct level).** Why? Venkatesh et al. explicitly derived UTAUT's Effort Expectancy *from* TAM's PEU (among others), so linking them helps avoid the **jangle fallacy** when searching for prior evidence. However, collapsing them silently into one node inside a vote-counting gap engine creates **fake conflicts** (your exact Gap #1) because their operational items and control covariates differ by theory. Store the paper's native construct + theory tag, link synonyms via a **reversible `family` / `alias` layer**, and forbid the "conflicting evidence" rule from firing across unconfirmed cross-theory aliases without flagging the theory mismatch.





### e. UX: 7 screens / 17 views and 28% of rows silently dropped

* **Fact:** Users must navigate 7 screens / 17 sub-views and pass four mandatory gates (extract, review every row, confirm every variable, merge synonyms) before seeing a single gap. Because 13 variables from Seyfi_2025, Seyfi_2025_2, and Foroughi_2025 remained `suggested`, **33 of 117 rows (28%) vanished silently** — deleting the only cleanly replicated 5-barrier model across two papers. Meanwhile, **100% of all 117 rows were approved**, including 20 `UNVERIFIED` rows and broken categorical moderation signs.


* **Opinion (Product Analyst):** The real UX problem is **inverted cognitive load + silent state gating**:
1. **You front-load tedious clerical work before delivering any value.** Making a student click "approve" 117 times and confirm 71 variables before seeing a single synthesis chart guarantees fatigue and rubber-stamping (proven by the 100% approval rate despite obvious errors).


2. **Hard gating (`confirmed == True`) punishes incomplete work silently instead of degrading gracefully.** Dropping 28% of the dataset without a giant red banner — and worse, requiring manual confirmation for obvious 1-to-1 names like `Usage Barrier` — sabotaged your own analysis.
3. **Reviewing everything equally wastes human attention.** Reviewing a verified direct row with an exact quote is a waste of time; reviewing an `UNVERIFIED` row, an `omnibus_summary` row, or a cross-theory merge is where human judgment actually matters.



### f. Scope sprawl: what to cut immediately

* **Fact:** ~60 modules (~18,000 lines), 7 screens / 17 views, 3 UI languages (VI, EN, zh-TW), ~12 unwired backend modules (Zotero sync, PRISMA screening, discovery, effect classifier, job queue, table auditor, Gap Card v2, exports), plus OpenAlex snowballing, novelty critic, and model builder. Time left: **10 days**.


* **Opinion (Product Analyst + ML Engineer):** You built a sprawling platform where **80% of the code is commodity plumbing that Elicit, ResearchRabbit, Rayyan, and Zotero already do better**, while the 20% that defines your project (gap accuracy and model synthesis) is broken.
* **Cut / freeze immediately (stop touching for the next 10 days):**
1. **Paper discovery / OpenAlex snowballing UI (Step 1b)** — tell users to bring PDFs from ResearchRabbit / Litmaps / Zotero.
2. **PRISMA screening, Zotero sync, job queue, table auditor, and all ~12 unwired modules** — leave them untouched/archived; delete from pitch narrative.
3. **Trilingual UI maintenance** — freeze at English-only (or keep existing keys untouched; do not write new VI/zh-TW translations during the 10-day sprint).
4. **Mandatory manual approval of every clean row & variable** — replace with exception-only review.
5. **Automated multi-query OpenAlex "novelty critic" rewrite loop** — 3 abstract queries gave `partly_done` on all 3 cards (zero discriminative signal). Replace with a single transparent "Check OpenAlex" button that shows top 5 matching titles/abstracts for the *human* to judge.







### g. Additional mistakes found in the dossier

1. **Dossier factual inconsistency on mixed prompt versions (Measurement/Hygiene Mistake):** Section 7.1's prose states *"3 papers were extracted with older prompts (v4.1 / v4.2)"*, but the table immediately above it lists **4 papers** — half the corpus — on old prompts: `AbouShouk_2025` (v4.1), `Bui_2025` (v4.2), `Chauhan_2025` (v4.2), and `Hu_2025` (v4.2). Running cross-paper synthesis on a database half-populated by legacy schemas invalidates any benchmark.


2. **Quote verification is failing your own target — and `omnibus_summary` hides it:** Only 62% of rows are `VERIFIED`, 21% `PAGE_FIXED`, and **17% `UNVERIFIED**` (Hu_2025: 6/13; Seyfi_2025: 6/16; Kumar_2025: 4/10; Bui_2025: 0/9 verified) — well below your $\ge 95\%$ page-grounding target. Even on `VERIFIED` papers (`Foroughi_2025`: 20/20; `Seyfi_2025_2`: 13/19), the model copied an omnibus summary sentence rather than specific hypothesis evidence, which passes string-matching checks while failing real academic traceability.


3. **Categorical moderation data-model bug:** Coding 4-group moderators like `Generation (Gen Z, Gen Y, Gen X, Baby Boomers)` or `Country (South Korea vs US)` as `linear_positive` / `linear_negative` is statistically meaningless. Categorical/multi-group moderation needs `group_difference_significant` / `group_difference_ns` + a `direction_note` (e.g., "stronger in Gen Z than Boomers").


4. **Role/entity-type blindness enables absurd causal graphs:** Nothing in `constructs` distinguishes a **stable trait / demographic** (`Consumer Innovativeness`, `Generation`, `Country`) from an **attitude / belief / behavior** (`Enjoyment`, `Trust`, `Intention`). Without a simple role tag (`antecedent_or_trait`, `mediator_state`, `outcome`, `contextual_moderator`), rule 2b will keep proposing traits as dependent variables.


5. **621 passing tests created an illusion of quality:** All 621 tests block network calls and mock LLMs. Unit-testing mocked JSON plumbing proves nothing about extraction recall, construct precision, or gap validity.


6. **Research model builder fails on its own evidence:** Every edge in the 3 saved models had direction `"?"` because it requires unanimous sign agreement and starts from a single gap pair rather than a coherent theoretical backbone (e.g., focal IVs + mediator + moderator + DV).



---

## 4. What to Change (Prioritized for a 10-Day Solo Sprint)

**Stop doing immediately:** Stop adding new features, stop wiring dormant modules, stop updating VI/zh-TW translations, stop claiming count-based rules detect "field gaps" from 8 papers, and stop blocking the graph on unconfirmed variables.

| Priority | Change | Links to Finding | Expected Effect | Effort | How to Measure Success |
| --- | --- | --- | --- | --- | --- |
| **1** | **Re-extract all 20 loaded papers on Prompt v5.1** (fix categorical moderation sign enum + force table-value extraction when prose is omnibus) | 3b, 3g (#1, #2, #3) | Doubles+ corpus (8 $\to$ 20 homogeneous GenAI-tourism papers), removes legacy v4.x noise, fixes multi-group moderation bugs | **M** (1–1.5 days) | 20/20 papers on v5.1; `UNVERIFIED` rate drops below 10%; 0 categorical moderators coded as `linear_*` |
| **2** | **Remove silent dropping: include `suggested` variables in Graph/Gaps with a badge + exception-only review** | 3e | Recovers the 28% dropped rows immediately (incl. Seyfi's 5-barrier replication); eliminates 117-click rubber-stamping | **S** (0.5 day) | 0% rows silently dropped; user only reviews flagged items (`UNVERIFIED`, low-confidence merges, cross-theory aliases) |
| **3** | **Fix normalization taxonomy: split outcome types, add `construct_role`, and separate `construct` vs. `cross_theory_family**` | 3d, 3g (#4) | Stops fake replications (use vs. buy vs. WOM), stops fake conflicts (TAM vs. UTAUT2), prevents traits from being proposed as DVs | **S–M** (1 day) | 0 traits proposed as DVs; 0 unflagged cross-theory merges; manual audit of all 20-paper constructs $\ge 90\%$ clean |
| **4** | **Replace/upgrade gap finders for small corpora ($N=10\text{–}30$):** kill naive `common_untested` (2b); add **Thin Evidence**, **Missing Mechanism (no mediator)**, **Method/Outcome Gap (paper-level audit)**, and **Clustered Author-Stated Gaps** | 3a, 3b, 3c | Transforms useless Cartesian noise into the exact gaps PhD supervisors look for; fixes the 57 unlinked author-stated sentences | **M** (1.5–2 days) | On 20 papers, $\ge 4$ gap types populate with real candidates; author-stated link rate rises from 10% (6/63) to $>70\%$ via LLM/fuzzy construct linking |
| **5** | **Enforce strict Provenance Lock + Deduplication in Gap Agent** | 3c, 3g (#5) | Prevents Gap #3-style hallucinations (card writer inventing a different RQ than the candidate) and stops PEU $\to$ BI from appearing twice as Type 1 & Type 6 | **S** (0.5 day) | 0 duplicate `(X, Y)` cards per query; deterministic check confirms card RQ matches candidate `(X, Y)` + role; 0 hallucinated "untested" claims when edge exists in DB |
| **6** | **Include Mediation & Moderation rows in Graph, Evidence Summary, and Gap Queries** | 3a, 3c | Stops discarding 32.5% of extracted rows (38/117); enables accurate answers like "1 direct, 1 mediated via attitude, 1 moderated by risk aversion" | **S** (0.5–1 day) | Querying enjoyment $\to$ intention surfaces Foroughi_2025 (direct + moderators) AND AbouShouk_2025 (mediated via attitude) |
| **7** | **Collapse UI from 7 screens / 17 views to 4–5 screens** (Section 5) and unhide Research Model Builder | 3e, 3f | Cuts user friction by >60%; makes the end-to-end demo legible to a professor/reviewer in 5 minutes | **M** (1 day) | Timed walkthrough: new user reaches cited gaps + draft model from loaded library in $<3$ clicks without getting blocked |
| **8** | **Upgrade Research Model Builder to start from a focal DV/gap + theory template, showing signed vote breakdown instead of `"?"**` | 3g (#6) | Turns useless `"?"` skeletons into defensible draft models (e.g., `+ (2/2)` or `mixed (+1, ns1)` + theory-anchored mediator/moderator) | **S** (0.5 day) | 0 unexplained `"?"` edges; every proposed hypothesis cites either library evidence or an explicit gap rationale |
| **9** | **Downgrade OpenAlex Critic from multi-loop LLM rewriter to transparent 1-click "External Sanity Check"** | 3f | Saves LLM latency/tokens and stops rubber-stamping everything as `partly_done`; lets the student inspect top 5 OpenAlex hits directly | **S** (0.5 day) | Faster gap flow; displays clickable DOIs/abstracts next to each Gap Card |
| **10** | **Run the scoped, bias-controlled Evaluation (Section 6) on the 20-paper corpus** | 3g (#5), Sec 6 | Turns "judged by feeling" into defensible quantitative tables for your course report/defense | **M** (2 days) | Completed evaluation report with extraction audit, 10-question comparison vs. vector-RAG baseline, and honest limitation log |

*Total estimated effort: ~9–10 days (fits your 10-day deadline if you ruthlessly refuse any new features).*

---

## 5. A Redesigned Minimal Flow (4 Screens)

This 4-screen flow gets a PhD student from a folder of PDFs to cited gaps and a draft research model with zero silent data drops and minimal human clicks:

```
[1. Papers & Extract] ──▶ [2. Exception Triage] ──▶ [3. Evidence & Gap Studio] ──▶ [4. Model & Export]
  (LLM extract + PDF         (Human fixes ONLY         (Deterministic audit +         (Deterministic skeleton +
   quote verifier)            flagged rows/merges)      LLM grounded synthesis)        LLM hypothesis prose)

```

1. **Screen 1 — Library & Extraction (`Papers`)**
* *Deterministic:* Drop PDFs $\to$ extract page text (PyMuPDF) + DOI/metadata (Crossref) + auto-extract paper attributes (design, estimator, country, sample $N$, outcome type: intention vs. actual behavior).
* *LLM:* Run Prompt v5.1 per paper (direct, mediation, moderation, theory, plus explicit **author-stated future research/limitations** with page numbers).
* *Deterministic self-check:* Verify verbatim quote + PDF page (`VERIFIED` / `PAGE_FIXED` / `UNVERIFIED`), assign default construct name + role (`trait/context`, `antecedent`, `mediator`, `outcome`), and **immediately mark all rows active** (flagged items carry a warning badge rather than disappearing).
* *Human action:* Upload PDFs, click "Extract".


2. **Screen 2 — Exception Triage (`Fix Flags Only`)**
* *Deterministic:* Filter the entire library down to ONLY items needing human judgment: (a) `UNVERIFIED` or `omnibus_summary` rows (shown with yellow-boxed PDF page), (b) proposed construct merges (especially cross-theory aliases like `Effort Expectancy` $\leftrightarrow$ `PEU`), and (c) anomalous `construct_role` assignments.
* *LLM:* Suggests construct aliases and role tags (batched); never silently merges across theories.
* *Human approval #1:* Fix or drop flagged rows; approve/reject suggested synonym merges (toggle whether to keep cross-theory links at `family` level vs. `construct` level). Clean, verified rows require zero clicks.


3. **Screen 3 — Evidence & Gap Studio (`Synthesis & Gaps`)**
* *Deterministic (Python):* Computes five transparent, deduplicated gap views over **all** direct, mediated, and moderated edges + paper metadata:
1. **Method & Context Audit** (e.g., "18/20 PLS-SEM, 17/20 cross-sectional intention, 0 actual behavior").
2. **Author-Stated Gaps** (extracted limitations/future work linked to constructs and clustered).
3. **Evidence Matrix (Direct + Mediators + Moderators)** around any focal construct/pair, tagging `strong`, `thin (1–2 studies)`, `mixed (with theory/measure split)`, or `unmediated`.
4. **Cross-Theory / Measurement Splits** (e.g., TAM vs. UTAUT2 operationalization).
5. **1-Click OpenAlex Sanity Check** (shows top 5 external abstracts; human judges novelty).


* *LLM:* Answers a user's focused gap question **strictly over the retrieved deterministic evidence pack** (including direct, mediated, moderated, and author-stated facts), writing a structured Gap Card with mandatory `[citekey, p. X]` citations and a deterministic post-check verifying that the card's constructs and claims match the evidence pack.
* *Human approval #2:* Edit and approve 1–3 Gap Cards (LangGraph `interrupt()` or simple SQLite save).


4. **Screen 4 — Model & Hypothesis Builder (`Research Model`)**
* *Accessible directly anytime* (from an approved Gap Card OR by picking any DV + theory backbone from the library).
* *Deterministic:* Builds the structural skeleton (focal IVs, mediator, moderator, DV), attaches exact library counts/signs (`+2 / ns1` with `[citekey, p. X]`), flags unsupported links as `Novel / Needs Theory Justification`, and renders the Graphviz DOT diagram.
* *LLM:* Drafts formal hypothesis statements ($H_1, H_2, \dots$) and short theoretical rationales grounded solely in the attached evidence + named theory.
* *Human approval #3:* Toggle edges on/off, finalize directions, and export to Excel (evidence matrix) + Word/Markdown (draft model + cited hypotheses).



---

## 6. Evaluation (Honest & Executable in 10 Days)

### Critique of Your Committed Targets

* **"On 10 test questions, $\ge 80\%$ top-3 accuracy, $\ge 90\%$ citation accuracy, 100% complete Gap Card fields, vs. vector-RAG baseline":**
* **100% complete Gap Card fields** is trivial (Pydantic schema validation guarantees it — do not treat it as an AI achievement).
* **$\ge 90\%$ citation accuracy** is genuinely meaningful **if** you define it strictly: *(a) the cited paper exists in the corpus, (b) the exact page contains the claim, AND (c) the claim matches the direction/role in that paper (no `omnibus_summary` cop-out)*. Right now you are at ~62% exact-page verified (`83%` with page-fix), so beating 90% will actually prove your extraction/verification fix worked.


* **$\ge 80\%$ top-3 accuracy on 10 questions** is meaningful *only* if the questions match what a 20-paper corpus can actually answer (evidence synthesis + author-stated gaps + method/mechanism gaps — NOT "is this a field-wide gap?"). Comparing against a clean **vector-RAG baseline** (chunked PDFs + same free LLM + simple prompt) is a strong, fair academic comparison — *provided* you use the same LLM and same 20 PDFs for both.


* **"Time Machine test (papers before year $T$ predict gaps studied after $T$, target $\ge 1/3$)":**
* **Opinion: Drop or explicitly descope this for the 10-day deadline.** All 8 analyzed papers are from **2025**, and your entire 20-paper library spans only 2021–2025 (ChatGPT launched Nov 2022, so almost all GenAI-in-tourism empirical papers are 2024–2025!). Splitting 20 papers by year $T$ leaves a tiny, statistically meaningless pre-$T$ training set (maybe 2–5 papers). Running a Time Machine test on 4 pre-2025 papers will produce garbage numbers and invite brutal questioning from any reviewer. Be honest in your course report: explain *why* the temporal concentration of GenAI tourism literature (2024–2025) makes retrospective splitting invalid here, and propose it as future work on a mature 10-year corpus (e.g., algorithm aversion 2015–2026).





### Concrete 2-Day Evaluation Plan (Days 8–9)

1. **Part A — Extraction & Normalization Audit (3–4 hours):**
* Randomly sample **5 of your 20 papers** (stratified across theories) and manually code every tested hypothesis (IV, DV, mediator/moderator, sign, exact PDF page) **before** looking at the app's v5.1 output.
* Report **Precision, Recall, Sign Accuracy, Role Accuracy (direct/med/mod), Exact-Page Quote Accuracy**, and **Normalization Error Rate** (false merges + false splits across all 20 papers). This directly addresses the failure modes documented in [Tan & D'Souza (2026)](https://arxiv.org/html/2602.10881v1).


2. **Part B — Unbiased 10-Question Benchmark vs. Vector-RAG Baseline (1 day):**
* **How to build the answer key without confirmation bias:**
* *Do NOT write questions by looking at what your gap rules happened to find.*
* Instead, build the 10 questions **before running the system** from three external sources: (a) 4 questions derived directly from the **Limitations / Future Research sections** of your 20 papers (e.g., "What mechanisms or moderators do authors flag as under-studied for GenAI travel adoption?"), (b) 3 **focal relationship queries** chosen from core constructs in your library (e.g., "What is known and missing about enjoyment $\to$ adoption intention?"), and (c) 3 **methodological/contextual synthesis queries** (e.g., "What outcome variables and research designs are missing across these 20 studies?").
* Write the gold-standard bullet points + exact `[citekey, p. X]` citations manually (or ideally have one fellow PhD student in your lab review/co-author 3–4 answer keys blindly) **before** running either system.


* **Baseline:** Build a clean 50-line Python vector-RAG baseline (PyMuPDF chunks $\to$ local embeddings / BM25 + top-8 chunks $\to$ **same free LLM** generating a structured Gap Card with page citations).
* **Scoring (blind if possible — shuffle System A vs. System B outputs before grading):**
* **Top-3 Recall / Hit Rate** against gold answer points (target $\ge 80\%$).
* **Strict Citation Accuracy:** % of cited `[citekey, p. X]` claims that genuinely appear on page `X` with the stated direction/meaning (target $\ge 90\%$).
* **Hallucination / False-Gap Rate:** % of generated gaps that are either causally nonsensical (trait as DV) or already tested inside the 20-paper corpus (target $0\%$).
* **Schema Completeness:** % of Gap Cards with all required fields (report alongside, don't brag on it).


* **Qualitative Check (optional bonus, 1 hour):** Ask 2–3 PhD peers/labmates to rate 5 anonymized Gap Cards (Research EZ vs. Vector-RAG) on a 1–5 scale for *Defensibility* and *Usefulness for a thesis proposal*.



---

## Verdict

**Change the core — do not keep it as-is, and do not throw it away.** The *extraction-to-structured-evidence* backbone (grounding $X \to Y$, mediators, moderators, and theories to exact PDF pages) is a genuine differentiator over paper-level tools like Elicit and SciSpace, and your 621-test SQLite/PyMuPDF engineering gives you a working base that you can rescue in 10 days. What must be **replaced** is the naive *"count direct edges over 8 papers $\to$ declare research gaps"* engine and the 17-view mandatory-confirmation UI: on a 10–30 paper PhD corpus, deterministic Python should serve as a **transparent evidence auditor** (surfacing thin evidence, missing mechanisms/moderators, method/outcome blind spots, cross-theory splits, and linked author-stated limitations across *all* rows without silent drops) while letting a provenance-locked LLM synthesize grounded Gap Cards and theory-backed draft models that you can honestly benchmark against vector-RAG.
