"""StabilTrace 0.5: bounded research prototype; not a validated regulatory system.
Independent implementation of linear ANCOVA/mean confidence bounds.
Only original-scale, one-attribute, one-sided, fixed-batch models are supported.
"""
from numbers import Real
import scipy
import hashlib, json, platform, math
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import brentq
from . import __version__

class InputError(ValueError):
    pass

REQUIRED = ("record_id", "batch", "time_month", "value", "unit")
SOURCE_69 = "https://docs.eaeunion.org/docs/ru-ru/01417663/clcd_14052018_69"
SOURCE_ICH = "https://database.ich.org/sites/default/files/Q1E_Guideline.pdf"


def finite_real(value):
    if not isinstance(value, Real) or isinstance(value, (bool, np.bool_)): return False
    try: return math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError): return False


def validate(data, spec, direction="decrease", strict=True, alpha=.05, alpha_pool=.25, horizon=60.):
    if not isinstance(data,pd.DataFrame): raise InputError("DATAFRAME_REQUIRED")
    if not data.columns.is_unique: raise InputError("DUPLICATE_COLUMNS")
    if any(c not in data for c in REQUIRED): raise InputError("MISSING_COLUMNS")
    if direction not in ("decrease","increase"): raise InputError("INVALID_DIRECTION")
    if not isinstance(strict,(bool,np.bool_)): raise InputError("INVALID_MODE")
    if not finite_real(spec): raise InputError("INVALID_SPEC")
    if not (finite_real(alpha) and finite_real(alpha_pool) and 0<alpha<.5 and 0<alpha_pool<1): raise InputError("INVALID_ALPHA")
    if not finite_real(horizon) or horizon<=0: raise InputError("INVALID_HORIZON")
    extra=set(data.columns)-set(REQUIRED)
    if extra: raise InputError("UNRECOGNIZED_COLUMNS:"+",".join(sorted(map(str,extra))))
    d=data[list(REQUIRED)].copy()
    if len(d)==0: raise InputError("EMPTY_DATA")
    if len(d)>5000: raise InputError("PROTOTYPE_ROW_LIMIT_5000")
    for c in ("record_id","batch","unit"):
        if d[c].isna().any() or d[c].astype(str).str.strip().eq("").any(): raise InputError("MISSING_ID_OR_UNIT")
        d[c]=d[c].astype(str).str.strip()
    if d.record_id.duplicated().any(): raise InputError("DUPLICATE_RECORD_ID")
    if d.unit.nunique()!=1: raise InputError("MIXED_UNITS")
    for c in ("time_month","value"):
        if d[c].map(lambda v: isinstance(v, (complex, np.complexfloating))).any(): raise InputError("COMPLEX_NUMERIC_VALUE")
        if d[c].map(lambda v: isinstance(v, (bool, np.bool_))).any(): raise InputError("BOOLEAN_NUMERIC_VALUE")
        try: d[c]=pd.to_numeric(d[c],errors="raise").astype(float)
        except (ValueError,TypeError): raise InputError("NON_NUMERIC")
        if not np.isfinite(d[c]).all(): raise InputError("NON_FINITE")
    if (d.time_month<0).any(): raise InputError("NEGATIVE_TIME")
    if d.time_month.max()>horizon: raise InputError("HORIZON_BEFORE_DATA")
    B=d.batch.nunique()
    if B>30: raise InputError("PROTOTYPE_BATCH_LIMIT_30")
    if strict and B<3: raise InputError("STRICT_REQUIRES_THREE_BATCHES")
    if any(g.time_month.nunique()<3 for _,g in d.groupby("batch")): raise InputError("THREE_DISTINCT_TIMES_REQUIRED")
    if len(d)<=2*B: raise InputError("INSUFFICIENT_RESIDUAL_DF")
    return d.sort_values(["batch","time_month","record_id"]).reset_index(drop=True)


def designs(idx,t,B):
    ind=np.eye(B)[idx]
    return {"separate":np.c_[ind,ind*t[:,None]],"common_slope":np.c_[ind,t],"pooled":np.c_[np.ones(len(t)),t]}


def ols(X,y):
    beta,_,rank,s=np.linalg.lstsq(X,y,rcond=None)
    if rank<X.shape[1]: raise InputError("RANK_DEFICIENT")
    if s[0]/s[-1]>1e10: raise InputError("ILL_CONDITIONED_DESIGN")
    df=len(y)-X.shape[1]
    if df<=0: raise InputError("INSUFFICIENT_RESIDUAL_DF")
    residual=y-X@beta
    tolerance=100.0*float((np.finfo(float).eps*len(y)*max(float(np.max(np.abs(y))),np.finfo(float).tiny))**2)
    if not np.isfinite(residual).all(): raise InputError("NUMERICAL_OVERFLOW")
    return {"beta":beta,"cov_unscaled":np.linalg.pinv(X)@np.linalg.pinv(X).T,"rss":float(residual@residual),"df":df,"residual":residual,"rss_tolerance":tolerance}


def nested_p(reduced,full,q):
    if full["rss"] <= full.get("rss_tolerance", 1e-20):
        return 0. if reduced["rss"] > 100*full.get("rss_tolerance", 1e-20) else None
    f=max(0.,(reduced["rss"]-full["rss"])/q)/(full["rss"]/full["df"])
    return float(stats.f.sf(f,q,full["df"]))


def vector(model,k,B,t):
    t=np.atleast_1d(t).astype(float)
    if model=="pooled": return np.c_[np.ones(len(t)),t]
    ind=np.tile(np.eye(B)[k],(len(t),1))
    return np.c_[ind,ind*t[:,None]] if model=="separate" else np.c_[ind,t]


def mean_limit(fit,model,k,B,t,direction,alpha=.05):
    X=vector(model,k,B,t)
    mean=X@fit["beta"]
    se=np.sqrt(np.maximum(0.,fit["rss"]/fit["df"]*np.einsum("ij,jk,ik->i",X,fit["cov_unscaled"],X)))
    return mean+(-1 if direction=="decrease" else 1)*stats.t.ppf(1-alpha,fit["df"])*se,mean


def first_cross(fit,model,k,B,spec,direction,horizon=60.,alpha=.05):
    # Safe gap is concave (linear minus nonnegative norm) on t>=0.
    # If initially safe, superlevel set is an interval; endpoint bracketing
    # finds its first positive exit without grid rounding.
    def gap(t):
        lim=mean_limit(fit,model,k,B,[t],direction,alpha)[0][0]
        return float((lim-spec)*(1 if direction=="decrease" else -1))
    if gap(0)<=0: return {"status":"CONFIDENCE_BOUND_FAILS_AT_BASELINE","months":None}
    if gap(horizon)>0: return {"status":"NO_CROSSING_WITHIN_HORIZON","months":None}
    root=float(brentq(gap,0,horizon,xtol=1e-10))
    return {"status":"CROSSING_FOUND","months":root}


def fit_analysis(data,spec,direction="decrease",strict=True,alpha=.05,alpha_pool=.25,horizon=60.):
    d=validate(data,spec,direction,strict,alpha,alpha_pool,horizon)
    labs,idx=np.unique(d.batch.to_numpy(),return_inverse=True);B=len(labs);t=d.time_month.to_numpy();y=d.value.to_numpy()
    Xs=designs(idx,t,B);fits={n:ols(X,y) for n,X in Xs.items()}
    ps=pi=None
    if B>1:
        ps=nested_p(fits["common_slope"],fits["separate"],B-1)
        pi=nested_p(fits["pooled"],fits["common_slope"],B-1)
    degenerate=fits["separate"]["rss"]<=fits["separate"]["rss_tolerance"]
    model="separate" if degenerate else ("pooled" if B==1 else "separate" if (ps is not None and ps<alpha_pool) else "common_slope" if (pi is not None and pi<alpha_pool) else "pooled")
    f=fits[model];Bfit=B
    per={str(l):first_cross(f,model,k if model!="pooled" else 0,Bfit,spec,direction,horizon,alpha) for k,l in enumerate(labs)}
    finite=[r["months"] for r in per.values() if r["months"] is not None]
    cross=min(finite) if finite else None
    if any(r["status"]=="CONFIDENCE_BOUND_FAILS_AT_BASELINE" for r in per.values()): cross=None
    if degenerate:
        per={str(l):{"status":"DEGENERATE_NOT_ESTIMABLE","months":None} for l in labs}
        finite=[];cross=None
    status="CONFIDENCE_BOUND_FAILS_AT_BASELINE" if any(r["status"]=="CONFIDENCE_BOUND_FAILS_AT_BASELINE" for r in per.values()) else "CROSSING_FOUND" if finite else "NO_CROSSING_WITHIN_HORIZON"
    if degenerate: status="DEGENERATE_NOT_ESTIMABLE"
    diagnostics=[]
    if degenerate: diagnostics.append("DEGENERATE_RESIDUAL_VARIANCE")
    raw_oos=bool((y<spec).any()) if direction=="decrease" else bool((y>spec).any())
    if raw_oos: diagnostics.append("OBSERVED_OUT_OF_SPEC")
    if d.duplicated(["batch","time_month","value","unit"],keep=False).any(): diagnostics.append("IDENTICAL_MEASUREMENT_CONTENT_REVIEW")
    if (d.groupby("batch").time_month.min()>0).any(): diagnostics.append("BASELINE_NOT_OBSERVED")
    if B>1 and not np.allclose(d.groupby("batch").time_month.max().to_numpy(),d.groupby("batch").time_month.max().iloc[0]): diagnostics.append("UNEQUAL_BATCH_FOLLOWUP")
    # Separate quadratic term per batch; this is an exploratory diagnostic,
    # not a validated acceptance test or proof of linearity.
    Xquad=np.c_[Xs["separate"],np.eye(B)[idx]*(t[:,None]**2)]
    curvature_p=None
    if len(y)>Xquad.shape[1] and np.linalg.matrix_rank(Xquad)==Xquad.shape[1]:
        try:
            quad=ols(Xquad,y);curvature_p=nested_p(fits["separate"],quad,B)
            if curvature_p is not None and curvature_p<.01: diagnostics.append("CURVATURE_REVIEW")
        except InputError:
            diagnostics.append("CURVATURE_NOT_EVALUABLE")
    else:
        diagnostics.append("CURVATURE_NOT_EVALUABLE")
    normal_p=float(stats.shapiro(f["residual"]).pvalue) if 3<=len(y)<=5000 and not degenerate else None
    if normal_p is not None and normal_p<.01: diagnostics.append("RESIDUAL_NORMALITY_REVIEW")
    variance_p=None
    if B>1 and not degenerate:
        groups=[fits["separate"]["residual"][idx==k] for k in range(B)]
        res=stats.levene(*groups,center="median")
        if np.isfinite(res.pvalue): variance_p=float(res.pvalue)
        if variance_p is not None and variance_p<.01: diagnostics.append("RESIDUAL_VARIANCE_REVIEW")
    return {"status":status,"model":model,"p_slope":ps,"p_intercept":pi,"alpha":alpha,"alpha_pool":alpha_pool,"spec":float(spec),"direction":direction,"strict":bool(strict),"horizon_months":float(horizon),"n":len(d),"batches":labs.tolist(),"observed_months_conservative":float(d.groupby("batch").time_month.max().min()),"crossing_months":cross,"per_batch":per,"diagnostics":diagnostics,"diagnostic_p":{"curvature":curvature_p,"shapiro":normal_p,"levene":variance_p},"repeat_time_rows":int(d.duplicated(["batch","time_month"],keep=False).sum()),"fit":{"beta":f["beta"].tolist(),"cov_unscaled":f["cov_unscaled"].tolist(),"rss":f["rss"],"df":f["df"]},"assumptions":"Fixed batches; independent observations; linear trend and common residual variance. Diagnostic non-rejection does not establish these assumptions."}


def extrapolation_rule(X,context):
    result={"status":"EXPERT_REVIEW_REQUIRED","ceiling_months":None,"rule_id":None,"source":SOURCE_69,"source_ich":SOURCE_ICH,"profile":"EAEU_69_2018_amendment86_2020","notes":[]}
    if not isinstance(context, dict): result["notes"]=["CONTEXT_OBJECT_REQUIRED"];return result
    if not finite_real(X) or X<=0: result["notes"]=["INVALID_OBSERVATION_DURATION"];return result
    try:
        json.dumps(context, allow_nan=False, sort_keys=True)
    except (TypeError, ValueError):
        result["notes"]=["FINITE_JSON_CONTEXT_REQUIRED"];return result
    allowed={"profile","storage","accelerated_change","intermediate_change","low_change_variability","amenable","analysis_performed","supporting_evidence","omission_justified","expert_classification_confirmed","independent_observations_confirmed","requested_months","conditions","attribute","product_scope","unit"}
    if set(context)-allowed: result["notes"]=["UNKNOWN_CONTEXT_FIELDS"];return result
    for k in ["accelerated_change","intermediate_change","low_change_variability","amenable","analysis_performed","supporting_evidence","omission_justified","expert_classification_confirmed","independent_observations_confirmed"]:
        if k in context and context[k] is not None and type(context[k]) is not bool: result["notes"]=["BOOLEAN_CONTEXT_REQUIRED"];return result
    if context.get("profile","EAEU_69")!="EAEU_69":result["notes"]=["UNSUPPORTED_PROFILE"];return result
    if context.get("product_scope")!="nonbiological_chemical_drug":result["notes"]=["UNSUPPORTED_PRODUCT_SCOPE"];return result
    if context.get("storage")!="room":result["notes"]=["UNSUPPORTED_STORAGE"];return result
    if context.get("expert_classification_confirmed") is not True:result["notes"]=["CLASSIFICATION_NOT_CONFIRMED"];return result
    a=context.get("accelerated_change");i=context.get("intermediate_change")
    if a is None: result["notes"]=["ACCELERATED_DATA_UNKNOWN"];return result
    if a is False and i is True:
        result["notes"]=["UNSUPPORTED_ACCELERATED_INTERMEDIATE_COMBINATION"];return result
    cap=None;rule=None
    if a:
        if i is None:result["notes"]=["INTERMEDIATE_DATA_UNKNOWN"];return result
        if i:cap=X;rule="EAEU_69_220";result["notes"]=["NO_EXTRAPOLATION_SHORTENING_MAY_BE_REQUIRED"]
        elif context.get("analysis_performed") is True and context.get("amenable") is True:
            result.update(status="REGULATORY_CONFLICT_REVIEW",rule_id="EAEU_69_219_VS_APPENDIX6",notes=["Paragraph219 min(2X,X+6); Appendix6 min(1.5X,X+6). No legal precedence inferred."],text_ceiling_months=min(2*X,X+6),diagram_ceiling_months=min(1.5*X,X+6));return result
        elif context.get("analysis_performed") is False or context.get("amenable") is False:
            if context.get("supporting_evidence") is not True:result["notes"]=["SUPPORTING_EVIDENCE_REQUIRED"];return result
            cap=X+3;rule="EAEU_69_219_NO_ANALYSIS"
        else:result["notes"]=["ANALYSIS_STATUS_UNKNOWN"];return result
    elif context.get("low_change_variability") is True:
        if context.get("omission_justified") is not True:result["notes"]=["OMISSION_JUSTIFICATION_REQUIRED"];return result
        cap=min(2*X,X+12);rule="EAEU_69_215"
    elif context.get("low_change_variability") is False:
        if context.get("supporting_evidence") is not True:result["notes"]=["SUPPORTING_EVIDENCE_REQUIRED"];return result
        if context.get("amenable") is True and context.get("analysis_performed") is True:cap=min(2*X,X+12);rule="EAEU_69_217_ANALYSIS"
        elif context.get("amenable") is False or context.get("analysis_performed") is False:cap=min(1.5*X,X+6);rule="EAEU_69_217_NO_ANALYSIS"
        else:result["notes"]=["ANALYSIS_STATUS_UNKNOWN"];return result
    else:result["notes"]=["LONG_TERM_CLASSIFICATION_UNKNOWN"];return result
    result.update(status="CEILING_CALCULATED_NOT_APPROVAL",ceiling_months=float(cap),rule_id=rule)
    return result


def model_selection_sensitivity(data, spec, direction="decrease", horizon=60., strict=True):
    """Exploratory comparator, not an alternative regulatory approval rule.

    Report a fixed separate-lines model using a common residual variance.
    It is not fitted to future batches and its nominal bounds are not simultaneous.
    """
    d=validate(data,spec,direction,strict,horizon=horizon)
    labs,idx=np.unique(d.batch.to_numpy(),return_inverse=True)
    B=len(labs);t=d.time_month.to_numpy();y=d.value.to_numpy()
    f=ols(designs(idx,t,B)["separate"],y)
    if f["rss"]<=f["rss_tolerance"]:
        return {"status":"NOT_ESTIMABLE","crossing_months":None,"per_batch":{},"model":"separate"}
    per={str(lab):first_cross(f,"separate",k,B,spec,direction,horizon) for k,lab in enumerate(labs)}
    if any(v["status"]=="CONFIDENCE_BOUND_FAILS_AT_BASELINE" for v in per.values()):
        return {"status":"BASELINE_FAILS","crossing_months":None,"per_batch":per,"model":"separate"}
    finite=[v["months"] for v in per.values() if v["months"] is not None]
    return {"status":"COMPARATOR_CALCULATED","crossing_months":min(finite) if finite else None,"per_batch":per,"model":"separate"}


def safe_analyze(data,spec,direction="decrease",context=None,strict=True,horizon=60.):
    if context is not None and not isinstance(context, dict):
        return {"status":"INVALID_CONTEXT","reason":"CONTEXT_OBJECT_REQUIRED","analysis":None,"rule":None,"requested_assessment":None,"version":__version__}
    context = {} if context is None else context
    if any(not isinstance(k,str) for k in context):
        return {"status":"INVALID_CONTEXT","reason":"STRING_CONTEXT_KEYS_REQUIRED","analysis":None,"rule":None,"requested_assessment":None,"version":__version__}
    try:
        json.dumps(context, allow_nan=False, sort_keys=True)
    except (TypeError, ValueError):
        return {"status":"INVALID_CONTEXT","reason":"FINITE_JSON_CONTEXT_REQUIRED","analysis":None,"rule":None,"requested_assessment":None,"version":__version__}
    try:
        with np.errstate(over="raise",invalid="raise",divide="raise"):
            analysis=fit_analysis(data,spec,direction,strict,horizon=horizon)
    except (InputError,ValueError,TypeError,OverflowError,FloatingPointError,RuntimeError,np.linalg.LinAlgError) as exc:
        return {"status":"INVALID_DATA","reason":str(exc),"analysis":None,"rule":None,"requested_assessment":None,"version":__version__}
    rule=extrapolation_rule(analysis["observed_months_conservative"],context)
    reasons=list(analysis["diagnostics"])
    if context.get("independent_observations_confirmed") is not True:reasons.append("INDEPENDENCE_NOT_CONFIRMED")
    if context.get("analysis_performed") is False:reasons.append("CONTEXT_CONTRADICTS_PERFORMED_ANALYSIS")
    if context.get("amenable") is not True: reasons.append("STATISTICAL_APPLICABILITY_NOT_CONFIRMED")
    if rule.get("rule_id")=="EAEU_69_220": reasons.append("SHORTENING_ASSESSMENT_REQUIRED")
    if not strict:reasons.append("EXPLORATORY_MODE")
    if any(not isinstance(context.get(k),str) or not context[k].strip() for k in ("conditions","attribute","unit")) or context.get("unit")!=str(data.unit.iloc[0]).strip():reasons.append("METADATA_INCOMPLETE_OR_UNIT_MISMATCH")
    if analysis["status"]=="CONFIDENCE_BOUND_FAILS_AT_BASELINE":reasons.append("BASELINE_CONFIDENCE_LIMIT_FAILS")
    if rule["status"]!="CEILING_CALCULATED_NOT_APPROVAL":reasons.append(rule["status"])
    sensitivity=model_selection_sensitivity(data,spec,direction,horizon,strict)
    req=context.get("requested_months");assessment=None
    sensitivity["requested_period_conflict"]=False
    if finite_real(req) and req>0 and analysis["model"]!="separate":
        selected_ok=analysis["status"]!="CONFIDENCE_BOUND_FAILS_AT_BASELINE" and (analysis["crossing_months"] is None or req<=analysis["crossing_months"]) and req<=horizon
        alternative_ok=sensitivity["status"]=="COMPARATOR_CALCULATED" and (sensitivity["crossing_months"] is None or req<=sensitivity["crossing_months"])
        if selected_ok and not alternative_ok:
            sensitivity["requested_period_conflict"]=True
            reasons.append("MODEL_SELECTION_SENSITIVITY_REVIEW")
    if req is not None:
        if not finite_real(req) or req<=0:
            reasons.append("INVALID_REQUESTED_PERIOD")
        elif not reasons:
            max_supported=min(rule["ceiling_months"],analysis["crossing_months"] if analysis["crossing_months"] is not None else horizon,horizon)
            factors={"rule_ceiling":rule["ceiling_months"],"search_horizon":horizon}
            if analysis["crossing_months"] is not None: factors["statistical_crossing"]=analysis["crossing_months"]
            assessment={"limiting_factors":[k for k,v in factors.items() if abs(v-max_supported)<1e-8],"requested_months":float(req),"screening_limit_months":float(max_supported),"result":"WITHIN_SCREENED_LIMITS_NOT_APPROVED" if req<=max_supported else "EXCEEDS_SCREENED_LIMITS"}
    status="EXPERT_REVIEW_REQUIRED" if reasons else "ANALYSIS_COMPLETE_NOT_APPROVAL"
    normalized=validate(data,spec,direction,strict,horizon=horizon)
    canonical=normalized.to_csv(index=False,lineterminator="\n",float_format="%.17g").encode()
    settings={"spec":float(spec),"direction":direction,"strict":bool(strict),"horizon_months":float(horizon),"alpha":.05,"alpha_pool":.25}
    context_hash=hashlib.sha256(json.dumps(context,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    settings_hash=hashlib.sha256(json.dumps(settings,sort_keys=True,allow_nan=False).encode()).hexdigest()
    codehash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    package_hash=hashlib.sha256(b"".join(p.name.encode()+b"\0"+p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))).hexdigest()
    return {"status":status,"review_reasons":reasons,"analysis":analysis,"rule":rule,"requested_assessment":assessment,"model_sensitivity":sensitivity,"version":__version__,"provenance":{"canonical_input_sha256":hashlib.sha256(canonical).hexdigest(),"engine_sha256":codehash,"package_sha256":package_hash,"context_sha256":context_hash,"settings_sha256":settings_hash,"settings":settings,"python":platform.python_version(),"numpy":np.__version__,"pandas":pd.__version__,"scipy":scipy.__version__},"disclaimer":"Research prototype. No GMP validation; no manufacturing or regulatory approval; no future-batch risk guarantee."}
