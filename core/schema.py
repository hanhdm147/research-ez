# core/schema.py
"""Pydantic models that force Gemini to return a fixed JSON structure."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class PaperInfo(BaseModel):
    """Paper-level information (one row per paper)."""

    title: str
    year: int
    country_or_context: str = Field(description="Country, region or industry studied.")
    sample_size: str = Field(description="Sample size and period, e.g. '1,200 firm-years, 2010-2020'.")
    main_method: str = Field(description="Main estimation method, e.g. 'System GMM'.")
    base_theories: List[str] = Field(description="Underlying theories, e.g. ['Agency Theory'].")
    # prompt v5: control variables are kept here, never as relationship rows
    control_variables: List[str] = Field(default_factory=list,
                                         description="Control variables / covariates, names only.")
    # prompt v5.1: paper-level TCCM fields (FB-10 / FB-21); optional so older extractions load
    country: Optional[str] = Field(default=None, description="Country or countries of the data, e.g. 'South Korea; USA'.")
    sample_n: Optional[int] = Field(default=None, description="Final sample size of the main study (a number).")
    data_collection_year: Optional[str] = Field(default=None, description="Year(s) the data were collected, e.g. '2023'.")
    cross_sectional: Optional[bool] = Field(default=None, description="True if all data come from one point in time.")
    outcome_classes: List[str] = Field(default_factory=list,
                                       description="Kinds of final outcome: intention, behaviour, wom, purchase, "
                                                   "satisfaction, attitude, other.")
    # prompt v5.2: study-table fields (FB-55, redesign step 5); optional so older extractions load
    research_focus: Optional[str] = Field(default=None, description="What the paper studies, at most 35 words: "
                                                                    "the phenomenon, the main predictors and outcomes; "
                                                                    "descriptive, no evaluation.")
    sample_profile: Optional[str] = Field(default=None, description="Who the respondents / units are and how "
                                                                    "they were recruited, e.g. 'Gen Z travellers, "
                                                                    "online panel (Prolific)'.")
    setting: Optional[str] = Field(default=None, description="Industry, service or platform setting, e.g. "
                                                             "'hotel booking with ChatGPT'.")
    focal_dvs: List[str] = Field(default_factory=list, description="The final dependent variable(s) of the "
                                                                   "paper's research model, names as in the paper.")


DESIGNS = ("SURVEY_SEM", "SURVEY_REGRESSION", "EXPERIMENT", "ARCHIVAL_ECONOMETRIC",
           "CONFIGURATIONAL_QCA_NCA", "META_ANALYSIS", "QUALITATIVE_PROPOSITION")


class PaperDesign(BaseModel):
    """Prompt v5: the research design, decided BEFORE the relationships are extracted."""

    primary_design: Literal["SURVEY_SEM", "SURVEY_REGRESSION", "EXPERIMENT", "ARCHIVAL_ECONOMETRIC",
                            "CONFIGURATIONAL_QCA_NCA", "META_ANALYSIS", "QUALITATIVE_PROPOSITION"]
    secondary_designs: List[str] = Field(default_factory=list, description="Other designs in the paper, if any.")
    has_numbered_hypotheses: bool = Field(description="True if the paper labels its hypotheses (H1, H2a...).")


class AuthorGap(BaseModel):
    """Prompt v5.1: a limitation or future-research sentence the authors wrote (FB-10, feeds FB-13)."""

    kind: Literal["limitation", "future_research"]
    quote: str = Field(description="The sentence copied word for word, at most 40 words.")
    page: int = Field(description="PDF page number ('--- Page N ---').")
    constructs: List[str] = Field(default_factory=list, description="Variables / constructs the sentence names.")
    theme: Optional[str] = Field(default=None, description="method | sample_context | construct | theory | outcome | other")


class PlannedHypothesis(BaseModel):
    """Prompt v5 blueprint: one hypothesis as the paper states it (hypothesis list / model figure),
    written before any result, so the rows below keep the paper's own labels."""

    hypothesis_id: str = Field(description="The paper's own label, e.g. 'H7a'.")
    structural_role: Literal["direct", "mediation", "moderation"]
    iv: str
    dv: str
    mediator: Optional[str] = None
    moderator: Optional[str] = None
    target_hypothesis: Optional[str] = Field(default=None, description="Moderation: the label of the direct "
                                                                         "hypothesis it moderates.")


class TestedRelationship(BaseModel):
    """One relationship tested by THIS paper (several rows per paper)."""

    hypothesis_id: str = Field(description="Hypothesis label, e.g. 'H1'. Use 'NA' if none.")
    iv: str = Field(description="Independent variable (construct name).")
    iv_measure: str = Field(description="How the independent variable is measured.")
    dv: str = Field(description="Dependent variable (construct name).")
    dv_measure: str = Field(description="How the dependent variable is measured, e.g. 'ROA'.")
    mediator: Optional[str] = Field(default=None, description="'Name (how it is measured)', or null.")
    moderator: Optional[str] = Field(default=None, description="'Name (how it is measured)', or null.")

    # Three analysis axes agreed in the design
    relation_type: Literal["causal", "associational", "configurational"]
    functional_form: Literal["linear_positive", "linear_negative", "not_significant", "nonlinear",
                             "group_difference"] = Field(
        description="What the paper FOUND. Moderation rows: sign of the interaction term (iv x moderator); "
                    "group_difference for a significant difference between groups of a categorical moderator.")
    structural_role: Literal["direct", "mediation", "moderation"]

    estimator: str = Field(description="Estimator used for this test, e.g. 'OLS', 'FE', 'System GMM'.")
    is_main_or_robustness: Literal["main", "robustness"]

    # Prompt v4: study design details, mainly for experimental / multi-study papers.
    # Optional, so older extractions (v3.x) still load.
    study_id: Optional[str] = Field(default=None, description="'Study 1', 'Study 2a', 'Pilot'...; null for a single-study paper.")
    conditions: Optional[str] = Field(default=None, description="Experiment: the levels compared or the subgroup, "
                                                               "e.g. 'utilitarian condition only'; null otherwise.")
    sample: Optional[str] = Field(default=None, description="Sample of this test, e.g. 'N = 400, Prolific'.")
    effect_size: Optional[str] = Field(default=None, description="Test statistic and effect size as printed, "
                                                                "e.g. 'F(1, 396) = 10.58, p = .001; d = 0.69'.")

    # Prompt v5: links and anchors (optional, so older extractions still load)
    target_hypothesis: Optional[str] = Field(default=None, description="Moderation row: label of the direct "
                                                                         "hypothesis it moderates.")
    table_ref: Optional[str] = Field(default=None, description="Results table and row, e.g. 'Table 5: PI x Habit -> BI'.")
    quote_type: Optional[Literal["specific", "omnibus_summary"]] = Field(
        default=None, description="omnibus_summary = one sentence that summarizes several tests.")
    # Prompt v5.1: categorical / multi-group moderator, e.g. "stronger for Gen Z than for Gen X"
    group_note: Optional[str] = Field(default=None, description="Which group shows the stronger effect; null otherwise.")

    # Evidence used for quote verification against the stored page text
    page: int = Field(description="PDF page number (as marked '--- Page N ---' in the input).")
    quote: str = Field(description="Exact verbatim sentence from the RESULTS on that page reporting this "
                                   "finding; never the hypothesis statement.")


class PaperExtraction(BaseModel):
    """Full extraction result for one paper."""

    citekey: str
    paper_info: PaperInfo
    # prompt v5: written BEFORE the relationships (design first, then the hypothesis list)
    paper_design: Optional[PaperDesign] = None
    hypotheses: List[PlannedHypothesis] = Field(default_factory=list)
    tested_relationships: List[TestedRelationship]
    # prompt v5.1: written AFTER the rows (limitations / future research of the authors)
    author_gaps: List[AuthorGap] = Field(default_factory=list)

class RunInfo(BaseModel):
    """How one extraction was made (filled by our code, never by the AI).
    Saved inside extraction_json so the eval harness can compare prompts and models."""

    prompt_version: str
    provider: str                 # "OpenRouter" or "Gemini"
    model: str                    # the model that really answered
    seconds: float                # time spent with that provider (its retries included)
    finished_at: str              # local time, "YYYY-MM-DD HH:MM:SS"


class ExtractionResult(PaperExtraction):
    """What extract_paper_data() returns: the AI answer plus run_info.
    Kept separate from PaperExtraction on purpose: PaperExtraction is the schema sent to
    Gemini, and the AI must not be asked to fill run_info."""

    run_info: Optional[RunInfo] = None
    checks: List[dict] = Field(default_factory=list)   # prompt v5 self-check (core/extract_check.py)


class NormalizedVariable(BaseModel):
    """Schema for a single normalized variable."""
    raw_name: str = Field(description="The exact original name from the paper extraction.")
    construct_name: str = Field(description="Standardized overarching theoretical concept (e.g., 'Firm Performance', 'Algorithm Aversion').")
    measure: str = Field(description="Specific measurement or operationalization used (e.g., 'ROA', 'Level III violations').")

class NormalizationList(BaseModel):
    """A list of normalized variables."""
    items: List[NormalizedVariable]

# ---------------------------------------------------------------- step 3: normalization (v2)
class ConstructSuggestion(BaseModel):
    """The AI's proposal for one variable (identified by the number we sent)."""
    var_id: int = Field(description="The number of the variable, exactly as given in the list.")
    construct_name: str = Field(description="Standard construct name: short, general, in English, Title Case. "
                                       "Reuse an existing construct from the dictionary when it fits.")
    polarity: int = Field(description="+1 if a higher value of the variable means MORE of the construct, "
                                      "-1 if it means LESS (e.g. 'picking time' for 'Service Efficiency' is -1).")
    is_new: bool = Field(description="True if the construct is not in the dictionary.")
    definition: str = Field(default="", description="One short sentence defining a NEW construct; empty otherwise.")


class ConstructSuggestionList(BaseModel):
    items: List[ConstructSuggestion]


class FamilySuggestion(BaseModel):
    """The AI's proposal for one construct of the dictionary (identified by the number we sent):
    an optional merge into a true synonym, and the broader family it belongs to."""
    construct_id: int = Field(description="The number of the construct, exactly as given in the list.")
    merge_into: str = Field(default="", description="Name of ANOTHER construct in the list that means exactly "
                                                    "the same thing in the same direction; empty if none.")
    family: str = Field(description="Broader family (higher-order construct): 1-3 words, English, Title Case.")
    family_polarity: int = Field(description="+1 if more of the construct means MORE of the family, -1 if LESS.")
    family_definition: str = Field(default="", description="One short sentence defining the family.")


class FamilySuggestionList(BaseModel):
    items: List[FamilySuggestion]


# ---------------------------------------------------------------- step 6b: gap agent (LangGraph)
class RouterAnswer(BaseModel):
    """How the router reads a question. Names outside the construct list are dropped afterwards."""
    gap_types: List[int] = Field(default_factory=list, description="Gap types asked for (1-8); empty = any.")
    x: Optional[str] = Field(default=None, description="Cause, exactly as in the construct list, or null.")
    y: Optional[str] = Field(default=None, description="Effect, exactly as in the construct list, or null.")
    keywords: List[str] = Field(default_factory=list, description="Up to 6 content words of the question.")


class GapCardText(BaseModel):
    """The only part of a Gap Card the AI writes; type, X, Y and citations come from core/gaps.py."""
    title: str = Field(description="At most 15 words.")
    description: str = Field(description="2-4 sentences: what is known and what is missing.")
    research_question: str = Field(description="One sentence.")
    search_queries: List[str] = Field(default_factory=list, description="2-3 short literature searches, 3-6 words each.")


# ---------------------------------------------------------------- step 6c: critic (OpenAlex)
class NoveltyVerdict(BaseModel):
    """One outside paper judged from its abstract. n = the number of the paper in the list."""
    n: int
    verdict: Literal["same", "similar", "unrelated"]
    why: str = Field(default="", description="At most 15 words.")


class NoveltyVerdicts(BaseModel):
    verdicts: List[NoveltyVerdict]


# ---------------------------------------------------------------- step 6d: research model
class Hypothesis(BaseModel):
    """The sentence of one relationship. The relationship itself is fixed by core/research_model.py."""
    id: str = Field(description="The id given in the list, e.g. 'H1'.")
    text: str = Field(description="One hypothesis sentence.")
    theory: str = Field(default="", description="A theory copied from the list, or empty.")


class HypothesisList(BaseModel):
    items: List[Hypothesis]
