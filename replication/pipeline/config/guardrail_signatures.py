"""Deterministic compiler-shield, fitness-function, and bugfix diff-mechanism signatures."""

from __future__ import annotations

import re
from typing import Any

TARGET_LANGUAGES = ("Java", "C#", "Go", "Rust")

LANGUAGE_TO_REGIME = {
    "Java": "Managed_OO",
    "C#": "Managed_OO",
    "Rust": "Compiled_Systems",
    "Go": "Compiled_Systems",
    "C++": "Compiled_Systems",
    "C": "Compiled_Systems",
    "TypeScript": "Dynamic_Gradual",
    "JavaScript": "Dynamic_Gradual",
    "Python": "Dynamic_Gradual",
    "Ruby": "Dynamic_Gradual",
    "PHP": "Dynamic_Gradual",
}

PR_SOURCE_EXT_BY_LANG = {
    "Java": (".java", ".kt"),
    "C#": (".cs",),
    "Go": (".go",),
    "Rust": (".rs",),
}

EXT_TO_SOURCE_LANG = {
    ".java": "Java",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".py": "Python",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".h": "C++",
    ".hpp": "C++",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".kt": "Kotlin",
}

# ---------------------------------------------------------------------------
# G-03: Build, Compiler Flag, Static Analyzer & Architecture Fitness Signatures
# ---------------------------------------------------------------------------

BUILD_SIGNATURES: dict[str, dict[str, re.Pattern[str]]] = {
    "Java": {
        "archunit": re.compile(
            r"(com\.tngtech\.archunit|archunit-junit|archunit-engine|@AnalyzeClasses|\bArchRule\b|\bArchUnit\b)",
            re.I,
        ),
        "errorprone": re.compile(r"(com\.google\.errorprone|error_prone_core|net\.ltgt\.errorprone)", re.I),
        "nullaway": re.compile(r"(com\.uber\.nullaway|\bNullAway\b)", re.I),
        "spotbugs": re.compile(
            r"(com\.github\.spotbugs|spotbugs-maven-plugin|spotbugs-gradle-plugin|"
            r"spotbugs-exclude\.xml|edu\.umd\.cs\.findbugs|findbugs-maven-plugin|\bspotbugs\b|\bfindbugs\b)",
            re.I,
        ),
        "checkstyle": re.compile(
            r"(maven-checkstyle-plugin|com\.puppycrawl\.tools|"
            r"id\s*(?:\(\s*|\s+)['\"]checkstyle['\"]|"
            r"apply\s+plugin:\s*['\"]checkstyle['\"]|"
            r"apply\s+from:[^\n]*checkstyle|"
            r"^\s*checkstyle\s*\{|"
            r"checkstyle(?:-suppressions)?\.xml|"
            r"Checkstyle//DTD Checkstyle Configuration|"
            r"<(?:artifactId>\s*checkstyle\s*</artifactId>|checkstyle\.version|version\.checkstyle|"
            r"plugin\.version\.checkstyle|checkstyle\.config\.location|checkstyle\.fail\.on\.violation|checkstyle\.skip)>|"
            r"\b(?:mvn|gradlew)\b[^\n]*\bcheckstyle\b|checkstyle:(?:check|checkstyle)|"
            r"\bcheckstyle(?:Main|Test|Lint|All)\b|checkstyle\s+plugin)",
            re.I | re.M,
        ),
        "pmd": re.compile(
            r"(maven-pmd-plugin|net\.sourceforge\.pmd|"
            r"id\s*(?:\(\s*|\s+)['\"]pmd['\"]|"
            r"apply\s+plugin:\s*['\"]pmd['\"]|"
            r"apply\s+from:[^\n]*\bpmd\b|"
            r"^\s*pmd\s*\{|"
            r"pmd(?:-ruleset)?\.xml|"
            r"<(?:artifactId>\s*pmd\s*</artifactId>|pmd\.version|version\.pmd|plugin\.version\.pmd)>|"
            r"\b(?:mvn|gradlew)\b[^\n]*\bpmd\b|pmd:(?:check|pmd)|\bpmd(?:Main|Test|All)\b|\bpmd\s+plugin)",
            re.I | re.M,
        ),
        "strict_compiler_warnings": re.compile(
            r"(-Werror|-Xlint:all|<failOnError>true</failOnError>|<failOnViolation>true</failOnViolation>|ignoreFailures\s*=\s*false)",
            re.I,
        ),
        "framework_di_orm": re.compile(
            r"(org\.springframework\.boot|springframework|jakarta\.persistence|javax\.persistence|hibernate-core|mybatis)",
            re.I,
        ),
    },
    "C#": {
        "netarchtest": re.compile(r"\b(NetArchTest|ArchUnitNET)\b", re.I),
        "nullable_enable": re.compile(r"<Nullable>\s*(enable|warnings)\s*</Nullable>", re.I),
        "treat_warnings_as_errors": re.compile(
            r"(<TreatWarningsAsErrors>\s*true\s*</TreatWarningsAsErrors>|<WarningsAsErrors>|[-/]warnaserror)",
            re.I,
        ),
        "roslyn_analyzers": re.compile(
            r"(<EnableNETAnalyzers>\s*true\s*</EnableNETAnalyzers>|<AnalysisLevel>|Microsoft\.CodeAnalysis|StyleCop\.Analyzers|SonarAnalyzer\.CSharp|Roslynator|Meziantou\.Analyzer)",
            re.I,
        ),
        "framework_di_orm": re.compile(
            r"(Microsoft\.EntityFrameworkCore|Microsoft\.AspNetCore|Microsoft\.Extensions\.DependencyInjection)",
            re.I,
        ),
    },
    "Rust": {
        "cargo_clippy_deny": re.compile(
            r"(clippy[^\n]*-D\s*warnings|\[lints\.clippy\]|\[workspace\.lints\.clippy\]|#!\[\s*deny\s*\(\s*warnings)",
            re.I,
        ),
        "rust_unsafe_forbid": re.compile(
            r"(unsafe_code\s*=\s*['\"](forbid|deny)['\"]|#!\[\s*forbid\s*\(\s*unsafe_code)",
            re.I,
        ),
        "cargo_deny_audit": re.compile(r"(cargo-deny|cargo-audit|deny\.toml)", re.I),
        "miri_sanitizers": re.compile(r"(\bmiri\b|cargo-llvm-cov)", re.I),
    },
    "Go": {
        "golangci_lint": re.compile(r"(golangci-lint|\.golangci\.(yml|yaml))", re.I),
        "go_vet": re.compile(r"\bgo\s+vet\b", re.I),
        "staticcheck_vuln": re.compile(r"\b(staticcheck|govulncheck|errcheck|gosec)\b", re.I),
        "race_detector": re.compile(r"(go\s+test[^\n]*-race|(?<![A-Za-z0-9_-])--?race\b)", re.I),
    },
}

# ---------------------------------------------------------------------------
# G-04: Bugfix Unified-Diff Mechanism Classifier
# ---------------------------------------------------------------------------

MECHANISM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Framework_DI_ORM_Config",
        re.compile(
            r"(@Autowired|@Bean|@Service|@Component|@Repository|@Configuration|@Value|@Qualifier|"
            r"@Entity|@Table|@Column|@OneToMany|@ManyToOne|@Transactional|@RequestMapping|@RestController|"
            r"@JsonProperty|@JsonIgnore|JsonSerializer|ObjectMapper|EntityManager|JpaRepository|Hibernate|"
            r"IServiceCollection|AddScoped|AddTransient|AddSingleton|AddDbContext|DbContext|DbSet<|"
            r"\[Inject\]|\[ApiController\]|\[FromBody\]|\[JsonPropertyName|System\.Text\.Json|"
            r"appsettings\.json|application\.(yml|yaml|properties)|spring\.|Class\.forName|GetType\(|"
            r"MethodInfo|PropertyInfo|reflection|dependency injection|autowire|bean definition|serialization)",
            re.I,
        ),
    ),
    (
        "Concurrency_Async_Lifetime",
        re.compile(
            r"(\bsynchronized\b|\bvolatile\b|CompletableFuture|ExecutorService|ConcurrentHashMap|"
            r"\basync\b|\bawait\b|Task<|ValueTask|CancellationToken|ConfigureAwait|SemaphoreSlim|\block\s*\(|"
            r"\bMutex\b|\bRwLock\b|\bArc<|\bPin<|tokio::|\bSend\b\s*\+|\bSync\b\s*\+|'static|"
            r"\bgo\s+func\b|\bchan\b|sync\.Mutex|sync\.RWMutex|sync\.WaitGroup|context\.WithCancel|"
            r"deadlock|race condition|data race|thread-?safe|lifetime|borrow checker)",
            re.I,
        ),
    ),
    (
        "Nullability_Option_Boundary",
        re.compile(
            r"(NullPointerException|NullReferenceException|Objects\.requireNonNull|ArgumentNullException|"
            r"@Nullable|@NonNull|@NotNull|Optional<|Optional\.ofNullable|\.orElse\(|"
            r"\?\?|\?\.|null\s*==|!=\s*null|==\s*null|is\s+null|is\s+not\s+null|"
            r"\bOption<|\.unwrap\(|\.expect\(|ok_or\(|if\s+err\s*!=\s*nil|\bnil\b|nil pointer)",
            re.I,
        ),
    ),
    (
        "Boundary_Import_Type_Contract",
        re.compile(
            r"(^\s*(import\s+|using\s+|use\s+|package\s+|mod\s+)|"
            r"\binterface\s+\w+|\btrait\s+\w+|\bimplements\s+|\bextends\s+|\boverride\b|"
            r"throws\s+\w+Exception|visibility|@Override|\bpublic\b|\bprivate\b|\binternal\b|\bpub\b|"
            r"signature|mismatch|incompatible types|deprecated|breaking change|schema)",
            re.M,
        ),
    ),
]


def classify_pr_source_language(src_files: set[str] | list[str]) -> tuple[str, dict[str, int]]:
    """Return dominant source extension language and per-language file counts for a PR."""
    counts: dict[str, int] = {}
    for path in src_files:
        low = path.lower()
        for ext, lang in EXT_TO_SOURCE_LANG.items():
            if low.endswith(ext):
                counts[lang] = counts.get(lang, 0) + 1
                break
    if not counts:
        return "Other", {}
    dom = max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
    return dom, counts


def extract_diff_changed_lines(diff_text: str) -> list[str]:
    """Extract only added/removed code lines (`+`/`-`) from unified diff text."""
    lines: list[str] = []
    for raw in diff_text.splitlines():
        if raw.startswith(("+++ ", "--- ", "@@ ", "diff --git ", "index ")):
            continue
        if raw.startswith(("+", "-")):
            lines.append(raw[1:])
    return lines


def classify_bugfix_diff(diff_text: str, commit_subject: str, language: str = "") -> dict[str, Any]:
    """
    Deterministically classify a bugfix commit into primary mechanism + all matched tags
    using changed diff lines (`+`/`-`) and commit subject.
    """
    changed_lines = extract_diff_changed_lines(diff_text)
    diff_body = "\n".join(changed_lines)
    basis = "diff_and_subject" if changed_lines else "subject_fallback"

    matched_categories: list[str] = []
    matched_tokens: list[str] = []

    for cat_name, pat in MECHANISM_PATTERNS:
        hits_diff = [m.group(0).strip() for m in pat.finditer(diff_body)]
        hits_subj = [m.group(0).strip() for m in pat.finditer(commit_subject or "")]
        hits = list(dict.fromkeys(hits_diff + hits_subj))
        if hits:
            matched_categories.append(cat_name)
            matched_tokens.extend(hits[:4])

    if not matched_categories:
        primary = "Pure_Domain_Logic"
        tags = ["Pure_Domain_Logic"]
    else:
        primary = matched_categories[0]
        tags = matched_categories

    return {
        "mechanism_primary": primary,
        "mechanism_tags": ";".join(tags),
        "matched_tokens": ";".join(list(dict.fromkeys(matched_tokens))[:10]),
        "classification_basis": basis,
        "diff_lines_scanned": len(changed_lines),
    }
