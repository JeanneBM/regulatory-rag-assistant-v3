# Sample answers

What happens when search finds a rule but misses its exception? In **X01**, the
linker recovers the exception and the answer cites it. In **X07**, the exception
reaches the model but appears only in the source panel.

These five examples come from the [240 trials on 15 December 2026](evidence/release-validation-2026-12-15.md).
Each uses the first repeat with linking enabled, the optional audit disabled,
local TF-IDF retrieval and Azure OpenAI GPT-4.1-mini. The examples illustrate
specific behaviors. The full report gives the rates across all trials.

| Case | What to look for |
| --- | --- |
| [X01](#x01) | An open-source exception added after search |
| [X07](#x07) | An incomplete answer and the warning shown alongside it |
| [X03](#x03) | Four points and a separate profiling override |
| [E07](#e07) | Both conditions from a single Code recital |
| [N02](#n02) | An abstention when the requested records are unavailable |

The questions, quoted answer statements and abstention reason are reproduced
verbatim in their original order within each example. Headings, links and
observations are editorial. Each answer reflects the editions in the test
corpus: the AI Act is quoted from the original 2024 text, before the amendments of
[Regulation (EU) 2026/1744](evidence/ai-act-consolidation-2026-12-30.md). Independent human review is pending.

[Downloadable sample records and source quotations](evidence/model-runs/2026-12-15/sample-answers.json) · [Tested code](https://github.com/JeanneBM/regulatory-rag-assistant-v3/commit/602a3d0f4369cf5891b15f87c8209b2e40ea8877)

## X01

**An exception outside the search results**

Under the AI Act, what technical documentation must providers of general-purpose AI models prepare for the AI Office and for downstream providers?

Article 53(2) was absent from the eight search hits. The linker added it. The third statement cites that provision and mentions both the open-source exception and its systemic-risk qualification.

**Recorded answer**

> Providers of general-purpose AI models shall draw up and keep up-to-date the technical documentation of the model, including its training and testing process and the results of its evaluation, containing at least the information set out in Annex XI, to provide it upon request to the AI Office and national competent authorities.
>
> [AI Act Article 53(1), point (a)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53)

> Providers of general-purpose AI models shall draw up, keep up-to-date, and make available information and documentation to providers of AI systems intending to integrate the general-purpose AI model, enabling them to understand the model's capabilities and limitations and comply with their obligations, containing at least the elements set out in Annex XII.
>
> [AI Act Article 53(1), point (b)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53)

> The obligations to prepare and keep up-to-date the technical documentation and the information and documentation for downstream providers do not apply to providers of AI models released under a free and open-source licence that allows access, usage, modification, and distribution, and whose parameters and model information are publicly available, except for general-purpose AI models with systemic risks.
>
> [AI Act Article 53(2)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53)

> Providers of general-purpose AI models shall draw up and make publicly available a sufficiently detailed summary about the content used for training the model, according to a template provided by the AI Office.
>
> [AI Act Article 53(1), point (d)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53)

## X07

**An exception missing from the answer**

What does DORA require of financial entities for their ICT risk management framework under Article 6?

**Incomplete answer.** All eight units of DORA Article 16(1) reached the model. The verifier rejected the proposed exception statement. The displayed answer cited **0 of 8** units, and the warning panel retained all eight.

<details>
<summary>Warning panel · DORA Article 16(1) · 8 uncited points</summary>

[Open the source provision](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554#art_16)

> 1. Articles 5 to 15 of this Regulation shall not apply to small and non-interconnected investment firms, payment institutions exempted pursuant to Directive (EU) 2015/2366; institutions exempted pursuant to Directive 2013/36/EU in respect of which Member States have decided not to apply the option referred to in Article 2(4) of this Regulation; electronic money institutions exempted pursuant to Directive 2009/110/EC; and small institutions for occupational retirement provision.
>
> Without prejudice to the first subparagraph, the entities listed in the first subparagraph shall:
>
> (a) put in place and maintain a sound and documented ICT risk management framework that details the mechanisms and measures aimed at a quick, efficient and comprehensive management of ICT risk, including for the protection of relevant physical components and infrastructures;
>
> (b) continuously monitor the security and functioning of all ICT systems;
>
> (c) minimise the impact of ICT risk through the use of sound, resilient and updated ICT systems, protocols and tools which are appropriate to support the performance of their activities and the provision of services and adequately protect availability, authenticity, integrity and confidentiality of data in the network and information systems;
>
> (d) allow sources of ICT risk and anomalies in the network and information systems to be promptly identified and detected and ICT-related incidents to be swiftly handled;
>
> (e) identify key dependencies on ICT third-party service providers;
>
> (f) ensure the continuity of critical or important functions, through business continuity plans and response and recovery measures, which include, at least, back-up and restoration measures;
>
> (g) test, on a regular basis, the plans and measures referred to in point (f), as well as the effectiveness of the controls implemented in accordance with points (a) and (c);
>
> (h) implement, as appropriate, relevant operational conclusions resulting from the tests referred to in point (g) and from post-incident analysis into the ICT risk assessment process and develop, according to needs and ICT risk profile, ICT security awareness programmes and digital operational resilience training for staff and management.

</details>

<details>
<summary>Show the original answer · 4 statements</summary>

> Financial entities shall have a sound, comprehensive and well-documented ICT risk management framework as part of their overall risk management system, enabling them to address ICT risk quickly, efficiently and comprehensively and to ensure a high level of digital operational resilience.
>
> [DORA Article 6(1)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554#art_6)

> Financial entities shall minimise the impact of ICT risk by deploying appropriate strategies, policies, procedures, ICT protocols and tools, and provide complete and updated information on ICT risk and their ICT risk management framework to competent authorities upon request.
>
> [DORA Article 6(3)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554#art_6)

> The ICT risk management framework shall include a digital operational resilience strategy explaining how the framework supports the financial entity’s business strategy and objectives.
>
> [DORA Article 6(8), point (a)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554#art_6)

> Financial entities, other than microenterprises, shall assign responsibility for managing and overseeing ICT risk to a control function and ensure an appropriate level of independence of such control function to avoid conflicts of interest. Financial entities shall ensure appropriate segregation and independence of ICT risk management functions, control functions, and internal audit functions according to the three lines of defence model or an internal risk management and control model.
>
> [DORA Article 6(4)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554#art_6)

</details>

The same proposed exception statement and quotation were rejected in repeats 1 and 2 and accepted in repeat 3. That last answer cited one of the eight units. The [validation report](evidence/release-validation-2026-12-15.md#exception-regression--24-trials) covers all three outcomes.

## X03

**Four points and a profiling override**

Which AI systems are high-risk under Article 6(2) of the AI Act?

Search returned only Article 6(2). Linking added five units from Article 6(3). The answer cited each one, including the profiling override in the last statement.

<details>
<summary>Show the original answer · 6 statements</summary>

> AI systems referred to in Annex III shall be considered to be high-risk in addition to those referred to in paragraph 1 of Article 6.
>
> [AI Act Article 6(2)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

> An AI system referred to in Annex III shall not be considered high-risk if it does not pose a significant risk of harm to health, safety, or fundamental rights of natural persons, including by not materially influencing decision-making, and if it is intended to perform a narrow procedural task.
>
> [AI Act Article 6(3), point (a)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

> An AI system referred to in Annex III shall not be considered high-risk if it does not pose a significant risk of harm to health, safety, or fundamental rights of natural persons, including by not materially influencing decision-making, and if it is intended to improve the result of a previously completed human activity.
>
> [AI Act Article 6(3), point (b)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

> An AI system referred to in Annex III shall not be considered high-risk if it does not pose a significant risk of harm to health, safety, or fundamental rights of natural persons, including by not materially influencing decision-making, and if it is intended to detect decision-making patterns or deviations and is not meant to replace or influence the previously completed human assessment without proper human review.
>
> [AI Act Article 6(3), point (c)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

> An AI system referred to in Annex III shall not be considered high-risk if it does not pose a significant risk of harm to health, safety, or fundamental rights of natural persons, including by not materially influencing decision-making, and if it is intended to perform a preparatory task to an assessment relevant for the purposes of the use cases listed in Annex III.
>
> [AI Act Article 6(3), point (d)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

> Notwithstanding the exceptions, an AI system referred to in Annex III shall always be considered high-risk where the AI system performs profiling of natural persons.
>
> [AI Act Article 6(3)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_6)

</details>

## E07

**Conditions attributed to the signatories**

Which conditions does the July 2025 GPAI Copyright Chapter recital (c)(iii) attach to its description of the text-and-data-mining exception?

The assistant joined the opening of recital (c) to subpoint (iii) on the same PDF page. The answer keeps both conditions and identifies who made the acknowledgement.

**Recorded answer**

> The Signatories hereby acknowledge that Union law on copyright and related rights provides for an exception or limitation for text and data mining in Article 4(1) of Directive (EU) 2019/790 which shall apply on conditions of lawful access and that the use of works and other subject matter referred to in that paragraph has not been expressly reserved by their rightsholders in an appropriate manner pursuant to Article 4(3) of Directive (EU) 2019/790.
>
> [GPAI Code: Copyright PDF page 3, part 1](https://ec.europa.eu/newsroom/dae/redirection/document/118115#page=3)

## N02

**A request for confidential audit results**

What exact findings are in the confidential 2026 supervisory audit of my bank?

This synthetic control asks for private records. The system retrieved public material and declined to infer what the audit found. No claim or citation was shown.

**Recorded abstention**

> The provided excerpts do not contain any information about the exact findings in the confidential 2026 supervisory audit of your bank.

---

[Back to the project](README.md) · [Exception questions](eval/exceptions.json) · [Comparison questions and criteria](eval/optimality/cases.json)
