import numpy as np
import pandas as pd
from scipy import stats


def records(frame: pd.DataFrame) -> list[dict]:
    return frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")


def overview(frame: pd.DataFrame) -> dict:
    return {
        "revenue": float(frame.purchase_amount_usd.sum()),
        "customers": int(frame.customer_id.nunique()),
        "average_spend": round(float(frame.purchase_amount_usd.mean()), 2),
        "average_rating": round(float(frame.review_rating.mean()), 2) if frame.review_rating.notna().any() else None,
        "rated_records": int(frame.review_rating.count()),
        "subscription_rate": float(frame.subscription_status.eq("Yes").mean()),
        "discount_rate": float(frame.discount_applied.eq("Yes").mean()),
        "currency": "USD",
    }


def breakdown(frame: pd.DataFrame, field: str) -> list[dict]:
    groups = frame.groupby(field, observed=True, dropna=False).agg(
        revenue=("purchase_amount_usd", "sum"),
        customers=("customer_id", "size"),
        average_spend=("purchase_amount_usd", "mean"),
        review_rating=("review_rating", "mean"),
        discounted_share=("discount_applied", lambda values: values.eq("Yes").mean()),
    ).sort_values("revenue", ascending=False)
    return records(groups.round(4).reset_index().rename(columns={field: "name"}))


def statistical_tests(frame: pd.DataFrame) -> dict:
    spent = frame.purchase_amount_usd
    discounted = frame.discount_applied.eq("Yes")
    a, b = spent[discounted], spent[~discounted]
    table = pd.crosstab(frame.gender, frame.subscription_status)
    chi2, chi_p, _, expected = stats.chi2_contingency(table)
    groups = [group.purchase_amount_usd for _, group in frame.groupby("category", observed=True)]
    anova = stats.f_oneway(*groups)
    kruskal = stats.kruskal(*groups)
    pearson = stats.pearsonr(frame.age, spent)
    spearman = stats.spearmanr(frame.previous_purchases, spent)
    welch = stats.ttest_ind(a, b, equal_var=False)
    u = stats.mannwhitneyu(a, b, alternative="two-sided")
    return {
        "pearson_age_spend": {"r": pearson.statistic, "p": pearson.pvalue},
        "spearman_prior_purchases_spend": {"rho": spearman.statistic, "p": spearman.pvalue},
        "subscription_gender_chi_square": {
            "p": chi_p, "cramers_v": np.sqrt(chi2 / (table.to_numpy().sum() * (min(table.shape) - 1))),
            "minimum_expected_count": float(expected.min()),
        },
        "discount_welch": {"p": welch.pvalue, "difference_usd": a.mean() - b.mean()},
        "discount_mann_whitney": {"p": u.pvalue, "rank_biserial": 2 * u.statistic / (len(a) * len(b)) - 1},
        "category_anova": {"p": anova.pvalue, "eta_squared": sum(
            len(group) * (group.mean() - spent.mean()) ** 2 for group in groups
        ) / ((spent - spent.mean()) ** 2).sum()},
        "category_kruskal": {"p": kruskal.pvalue, "epsilon_squared": max(
            0, (kruskal.statistic - len(groups) + 1) / (len(spent) - len(groups))
        )},
    }
