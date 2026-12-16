/* Hireframe shared pure eligibility, exclusion, and application-state helpers.
   Exposed as window.HireframeEligibility in browser and module.exports in Node. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.HireframeEligibility = factory();
  }
}(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  function normCo(s) {
    return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  function compactCo(s) {
    return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
  }

  function hostOf(s) {
    var m = String(s || "").toLowerCase().match(/(?:https?:\/\/)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)/);
    return m ? m[1] : "";
  }

  function companyMatches(a, b, dreamObj, rowObj) {
    var na = normCo(a), nb = normCo(b);
    if (na && na === nb) return true;
    var ca = compactCo(a), cb = compactCo(b);
    if (ca.length >= 3 && cb.length >= 3 && (ca.indexOf(cb) >= 0 || cb.indexOf(ca) >= 0)) return true;
    if (dreamObj && rowObj) {
      var dHosts = [hostOf(dreamObj.careers_url), hostOf(dreamObj.news_url)].filter(Boolean);
      var rHosts = [hostOf(rowObj.raw && rowObj.raw.url), hostOf(rowObj.source)].filter(Boolean);
      if (dHosts.some(function (h) { return rHosts.indexOf(h) >= 0; })) return true;
    }
    return false;
  }

  function rawField(r, key) {
    if (!r) return "";
    if (r.raw && r.raw[key] != null) return String(r.raw[key]);
    if (r[key] != null) return String(r[key]);
    return "";
  }

  function isLegacyDreamWatchRow(r) {
    if (!r) return false;
    var src = rawField(r, "source") || String(r.source || "");
    var notes = rawField(r, "notes") || String(r.notes || "");
    return /^dream:/i.test(src) && /^dream watch/i.test(notes);
  }

  var APPLIED_STATUSES = {
    "applied": true,
    "screen": true,
    "interview": true,
    "offer": true
  };

  function isAppliedRecord(r) {
    if (!r) return false;
    var da = (r.dApplied ? "1" : "") || rawField(r, "date_applied").trim();
    if (da) return true;
    var st = rawField(r, "status").trim().toLowerCase();
    if (APPLIED_STATUSES[st] || st.indexOf("in conversation") === 0) return true;
    return false;
  }

  var CLOSED_STATUSES = {
    "closed": true,
    "expired": true,
    "withdrawn": true,
    "skipped": true,
    "not eligible": true,
    "gated": true,
    "rejected": true
  };

  function isClosedOrIneligible(r) {
    if (!r) return true;
    var gate = rawField(r, "gate_result") || String(r.gate || "");
    if (r.gated || gate.toLowerCase().indexOf("fail") === 0) return true;
    var out = (rawField(r, "outcome") || String(r.outcome || "")).trim().toLowerCase();
    if (out === "rejected" || out === "rejected-auto" || out === "no-response" || out === "withdrawn") return true;
    var st = rawField(r, "status").trim().toLowerCase();
    return Boolean(CLOSED_STATUSES[st]);
  }

  function isNeverApply(r, neverApplyList) {
    if (!r || !Array.isArray(neverApplyList) || !neverApplyList.length) return false;
    var co = (rawField(r, "company") || String(r.company || "")).trim();
    if (!co) return false;
    for (var i = 0; i < neverApplyList.length; i++) {
      var entry = String(neverApplyList[i] || "").trim();
      if (entry && companyMatches(co, entry, null, r)) return true;
    }
    return false;
  }

  function isEligibleForDreamFilter(r, neverApplyList) {
    if (!r || !r.dream) return false;
    if (isLegacyDreamWatchRow(r)) return false;
    if (isNeverApply(r, neverApplyList)) return false;
    return true;
  }

  function isEligibleForOpportunities(r, opts) {
    opts = opts || {};
    if (!r || (!r.company && !r.role)) return false;
    if (isLegacyDreamWatchRow(r)) return false;
    if (isNeverApply(r, opts.neverApply)) return false;
    if (!opts.showClosed && isClosedOrIneligible(r)) return false;
    return true;
  }

  function isEligibleForCraftSelector(r, opts) {
    opts = opts || {};
    if (!r || !r.company) return false;
    if (isLegacyDreamWatchRow(r)) return false;
    if (isNeverApply(r, opts.neverApply)) return false;
    if (isClosedOrIneligible(r)) return false;
    if (isAppliedRecord(r)) return false;
    if ((rawField(r, "outcome") || String(r.outcome || "")).trim()) return false;
    return true;
  }

  var PRE_APP_RECIPES = {
    "prepare_application": true,
    "evaluate_fit": true,
    "select_case_studies": true
  };

  function isEligibleForRecipeSelector(r, recipeId, opts) {
    opts = opts || {};
    if (!r || (!r.company && !r.role)) return false;
    if (isLegacyDreamWatchRow(r)) return false;
    if (isNeverApply(r, opts.neverApply)) return false;
    var st = rawField(r, "status").trim().toLowerCase();
    var gate = (rawField(r, "gate_result") || String(r.gate || "")).toLowerCase();
    if (r.gated || gate.indexOf("fail") === 0 || st === "not eligible" || st === "gated" || st === "skipped") {
      return false;
    }
    if (PRE_APP_RECIPES[recipeId]) {
      return !isClosedOrIneligible(r) && !isAppliedRecord(r);
    }
    return true;
  }

  function primaryActionForOpportunity(r, lang) {
    var es = lang === "es";
    if (!r) return { act: "opp-view-tracker", label: es ? "Ver en Seguimiento" : "View in Tracker" };
    var st = rawField(r, "status").trim().toLowerCase();
    var out = (rawField(r, "outcome") || String(r.outcome || "")).trim().toLowerCase();
    if (r.stateKey === "interview" || st === "interview" || st === "screen" || st.indexOf("in conversation") === 0 || out === "interview" || out === "offer") {
      return { act: "board-interview", label: es ? "Preparar entrevista" : "Prepare interview" };
    }
    if (isClosedOrIneligible(r)) {
      return { act: "opp-view-tracker", label: es ? "Ver en Seguimiento" : "View in Tracker" };
    }
    if (isAppliedRecord(r)) {
      return { act: "board-followup", label: es ? "Preparar seguimiento" : "Prepare follow-up" };
    }
    return { act: "opp-prepare", label: es ? "Preparar candidatura" : "Prepare application" };
  }

  function resolveDreamItems(rows, dreams, neverApplyList) {
    var matchedDreams = {};
    var dreamRows = [];
    var legacySkipped = 0;
    var dreamList = Array.isArray(dreams) ? dreams : [];

    (Array.isArray(rows) ? rows : []).forEach(function (r) {
      if (!r || !r.dream) return;
      if (isLegacyDreamWatchRow(r)) { legacySkipped++; return; }
      if (isNeverApply(r, neverApplyList)) return;
      var dMatch = null;
      for (var i = 0; i < dreamList.length; i++) {
        var d = dreamList[i];
        if (d && companyMatches(d.company, r.company, d, r)) {
          dMatch = d;
          matchedDreams[i] = true;
          break;
        }
      }
      dreamRows.push({ r: r, d: dMatch });
    });

    var watchCos = dreamList.filter(function (d, idx) {
      if (!d || matchedDreams[idx]) return false;
      if (isNeverApply({ company: d.company, source: d.careers_url || d.news_url || "" }, neverApplyList)) return false;
      return true;
    });

    // Count unique companies across dreamRows and unmatched watchCos
    var uniqueCos = [];
    function addUniqueCo(coName, dreamObj, rowObj) {
      for (var j = 0; j < uniqueCos.length; j++) {
        if (companyMatches(uniqueCos[j].name, coName, dreamObj || uniqueCos[j].dreamObj, rowObj || uniqueCos[j].rowObj)) {
          return;
        }
      }
      uniqueCos.push({ name: coName, dreamObj: dreamObj, rowObj: rowObj });
    }
    dreamRows.forEach(function (item) {
      addUniqueCo(item.r.company || (item.d && item.d.company) || "", item.d, item.r);
    });
    watchCos.forEach(function (d) {
      addUniqueCo(d.company || "", d, null);
    });

    return {
      dreamRows: dreamRows,
      watchCos: watchCos,
      legacySkipped: legacySkipped,
      uniqueCount: uniqueCos.length
    };
  }

  var MILESTONE_COLS = [
    "reached_response", "date_responded",
    "reached_interview", "date_interview",
    "reached_offer", "date_offer"
  ];

  function isMilestoneFlag(v) {
    return /^(1|true|yes)$/i.test(String(v || "").trim());
  }

  function isIsoDate(v) {
    return /^\d{4}-\d{2}-\d{2}$/.test(String(v || "").trim());
  }

  function reachedOffer(r) {
    if (!r) return false;
    if (isMilestoneFlag(rawField(r, "reached_offer")) || isIsoDate(rawField(r, "date_offer"))) return true;
    var st = rawField(r, "status").trim().toLowerCase();
    var out = (rawField(r, "outcome") || String(r.outcome || "")).trim().toLowerCase();
    return out === "offer" || st === "offer";
  }

  function reachedInterview(r) {
    if (!r) return false;
    if (reachedOffer(r)) return true;
    if (isMilestoneFlag(rawField(r, "reached_interview")) || isIsoDate(rawField(r, "date_interview"))) return true;
    var st = rawField(r, "status").trim().toLowerCase();
    var out = (rawField(r, "outcome") || String(r.outcome || "")).trim().toLowerCase();
    return out === "interview" || st === "interview" || st === "screen" || st.indexOf("in conversation") === 0;
  }

  function reachedResponse(r) {
    if (!r) return false;
    if (reachedInterview(r)) return true;
    if (isMilestoneFlag(rawField(r, "reached_response")) || isIsoDate(rawField(r, "date_responded"))) return true;
    var out = (rawField(r, "outcome") || String(r.outcome || "")).trim().toLowerCase();
    return Boolean(out && out !== "no-response");
  }

  function isInboundOpportunity(r) {
    if (!r) return false;
    return !isAppliedRecord(r) && (reachedResponse(r) || reachedInterview(r) || reachedOffer(r));
  }

  function latchMilestones(raw, eventDate) {
    if (!raw || typeof raw !== "object") return raw;
    var dt = isIsoDate(eventDate) ? String(eventDate).trim()
      : (isIsoDate(raw.date_outcome) ? String(raw.date_outcome).trim() : "");
    var st = String(raw.status || "").trim().toLowerCase();
    var out = String(raw.outcome || "").trim().toLowerCase();

    if (out === "offer" || st === "offer") {
      raw.reached_offer = "1";
      if (!String(raw.date_offer || "").trim() && dt) raw.date_offer = dt;
      raw.reached_interview = "1";
      raw.reached_response = "1";
    } else if (out === "interview" || st === "interview" || st === "screen" || st.indexOf("in conversation") === 0) {
      raw.reached_interview = "1";
      if (!String(raw.date_interview || "").trim() && dt) raw.date_interview = dt;
      raw.reached_response = "1";
      if (!String(raw.date_responded || "").trim() && dt) raw.date_responded = dt;
    } else if (out && out !== "no-response") {
      raw.reached_response = "1";
      if (!String(raw.date_responded || "").trim() && dt) raw.date_responded = dt;
    }
    return raw;
  }

  return {
    MILESTONE_COLS: MILESTONE_COLS,
    companyMatches: companyMatches,
    isLegacyDreamWatchRow: isLegacyDreamWatchRow,
    isMilestoneFlag: isMilestoneFlag,
    isIsoDate: isIsoDate,
    isAppliedRecord: isAppliedRecord,
    reachedOffer: reachedOffer,
    reachedInterview: reachedInterview,
    reachedResponse: reachedResponse,
    isInboundOpportunity: isInboundOpportunity,
    latchMilestones: latchMilestones,
    isClosedOrIneligible: isClosedOrIneligible,
    isNeverApply: isNeverApply,
    isEligibleForDreamFilter: isEligibleForDreamFilter,
    isEligibleForOpportunities: isEligibleForOpportunities,
    isEligibleForCraftSelector: isEligibleForCraftSelector,
    isEligibleForRecipeSelector: isEligibleForRecipeSelector,
    primaryActionForOpportunity: primaryActionForOpportunity,
    resolveDreamItems: resolveDreamItems
  };
}));
