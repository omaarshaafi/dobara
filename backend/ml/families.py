"""Which clauses of the sample policy can properly support each reason for rejection.

Used only for evaluation. It is the answer key for clause search and the clause audit.
"""

FAMILIES: dict[str, set[str]] = {
    "ped_nondisclosure": {"7.1", "7.4"},
    "ped_waiting": {"4.1", "2.5"},
    "specific_waiting": {"4.2"},
    "initial_waiting": {"4.3"},
    "not_necessary": {"5.1", "2.4", "5.2"},
    "excluded_treatment": {"5.3", "5.4", "5.5", "5.7", "5.8", "5.10", "5.11", "5.12", "5.2"},
    "unproven_treatment": {"5.9"},
    "documents_missing": {"6.2"},
    "late_intimation": {"6.1", "6.2"},
    "policy_lapsed": {"7.3", "2.6"},
    "deduction": {"3.2", "3.6", "3.7", "6.4", "6.5", "1.1", "3.9"},
    "facility": {"2.2", "2.3", "5.6", "2.7", "3.5"},
}
