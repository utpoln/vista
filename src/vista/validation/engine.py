"""Modules C-E: the VISTA decision procedure.

For every proposed mapping m = (t, s, tau):
  1. evaluate the typed constraints (three-valued);
  2. if a *non-repairable* constraint is violated -> try bounded alternative-candidate
     repair, else REJECT;
  3. if only the transformation is wrong (C3/C8 violated, dimension SAT) -> deterministic
     conversion repair, then re-validate;
  4. if an evidence obligation of the target is UNK -> ABSTAIN;
  5. otherwise ACCEPT (or ACCEPT_REPAIRED).
Absent mappings (s = None) are passed through unchanged: VISTA validates proposals, it
does not invent new correspondences.
"""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from typing import Optional

from ..metadata import Profile, extract_source_profile, extract_target_profile
from ..schema import Mapping, Schema, Transform
from .constraints import ALL_CONSTRAINTS, SAT, VIOL, UNK, NA, evaluate_all, obligations
from ..repair.repair import conversion_repair, alternative_candidates
from ..units import angle_convention_ambiguous

ACCEPT, ACCEPT_REPAIRED, REJECT, ABSTAIN, NO_MATCH = "ACCEPT", "ACCEPT_REPAIRED", "REJECT", "ABSTAIN", "NO_MATCH"
REPAIRABLE = {"C3_conversion", "C8_cardinality", "C9_domain"}


@dataclass
class VistaConfig:
    enabled: list = field(default_factory=lambda: list(ALL_CONSTRAINTS))
    use_obligations: bool = True        # False -> UNK never causes abstention (closed-world ablation)
    closed_world: bool = False          # True -> UNK treated as SAT everywhere
    repair_conversion: bool = True
    repair_alternative: bool = True
    alt_k: int = 3
    unique_alternative: bool = True     # repair by alternative only if exactly one candidate qualifies
    # ---- post-hoc options (correction round, tier T2); defaults reproduce the T1 behaviour exactly ----
    unknown_as_violation: bool = False  # strict two-valued baseline: UNK treated as VIOL everywhere
    applicability_gate: bool = False    # bypass VISTA for targets without measurement annotations
    angle_ambiguity_abstain: bool = False  # C3 := UNK when a conversion depends on the rev <-> 1/time convention
    order_independent: bool = False     # alternative repair that does not depend on target order
    # ---- VISTA v2 extension (final validation round; see VISTA_V2_CHANGELOG.md) ----
    # "full": every obligation of constraints.obligations (v1, v2 primary); "dimensional": only C1-C3 must be SAT,
    # contextual obligations (C4 pressure reference, C5 aggregation, C6 identifier, C7 temporal) are not required
    # (their violations still reject). Secondary policy, frozen before fresh evaluation; never tuned on test references.
    obligation_policy: str = "full"

    @classmethod
    def v2(cls, **kw) -> "VistaConfig":
        """VISTA v2: v1 constraints and repairs plus abstention on quantity-kind (angle) ambiguity, permutation-
        invariant alternative repair and the measurement-semantic applicability gate. Unit parsing changes
        (pressure-reference suffixes, ampere aliases) are selected process-wide with VISTA_VERSION=2."""
        base = dict(angle_ambiguity_abstain=True, order_independent=True, applicability_gate=True)
        base.update(kw)
        return cls(**base)


@dataclass
class Decision:
    target: str
    proposed_source: Optional[str]
    proposed_transform: dict
    outcome: str
    final_source: Optional[str]
    final_transform: Optional[dict]
    repair: Optional[str] = None        # conversion | alternative | None
    statuses: dict = field(default_factory=dict)
    reasons: dict = field(default_factory=dict)
    unmet_obligations: list = field(default_factory=list)
    runtime_ms: float = 0.0

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class Vista:
    def __init__(self, source: Schema, target: Schema, config: Optional[VistaConfig] = None):
        self.src, self.tgt = source, target
        self.cfg = config or VistaConfig()
        self.sp = {a.name: extract_source_profile(a, source.description or "") for a in source.attributes}
        self.tp = {a.name: extract_target_profile(a) for a in target.attributes}

    def measurement_target(self, t: str) -> bool:
        """Applicability gate (post-hoc, T2). A target is in VISTA's scope iff its own schema entry carries an
        information-model annotation (category/type/sub-type/statistic) or a documented unit. Uses only the
        target schema; never dataset names, references or results."""
        a = self.tgt.get(t)
        return bool(a and (a.category or a.type or a.subtype or a.statistic or a.unit))

    # ------------------------------------------------------------------
    def _eval(self, t: str, s: str, tr: Transform) -> dict:
        res = evaluate_all(self.sp[s], self.tp[t], tr, self.src.get(s), self.cfg.enabled)
        if self.cfg.angle_ambiguity_abstain and "C3_conversion" in res and res["C3_conversion"][0] in (SAT, VIOL) \
                and angle_convention_ambiguous(self.sp[s].unit, self.tp[t].unit):
            res["C3_conversion"] = (UNK, "rotational-frequency vs angular-velocity convention ambiguous")
        if self.cfg.unknown_as_violation:
            res = {k: ((VIOL, v[1] + " [unknown treated as violation]") if v[0] == UNK else v) for k, v in res.items()}
        if self.cfg.closed_world:
            res = {k: ((SAT, v[1] + " [closed-world]") if v[0] == UNK else v) for k, v in res.items()}
        return res

    def _unmet(self, t: str, res: dict) -> list[str]:
        if not self.cfg.use_obligations or self.cfg.closed_world:
            return []
        ob = obligations(self.tp[t])
        if self.cfg.obligation_policy == "dimensional":
            ob = [c for c in ob if c in ("C1_type", "C2_dimension", "C3_conversion")]
        elif self.cfg.obligation_policy != "full":
            raise ValueError(f"unknown obligation_policy {self.cfg.obligation_policy!r}")
        return [c for c in ob if c in self.cfg.enabled and res[c][0] == UNK]

    @staticmethod
    def _violations(res: dict) -> list[str]:
        return [c for c, (st, _) in res.items() if st == VIOL]

    # ------------------------------------------------------------------
    def decide(self, m: Mapping, used_sources: Optional[set] = None) -> Decision:
        t0 = time.perf_counter()
        used_sources = used_sources or set()
        d = Decision(m.target, m.source, m.transform.to_dict(), NO_MATCH, None, None)
        if m.target not in self.tp:
            d.outcome = REJECT; d.reasons = {"target": "unknown target attribute"}
            return d
        if m.source is None:
            d.runtime_ms = (time.perf_counter() - t0) * 1e3
            return d
        if self.cfg.applicability_gate and not self.measurement_target(m.target):
            # outside VISTA's scope: keep the proposer's mapping unchanged (an unknown column cannot be executed)
            if m.source in self.sp:
                d.outcome, d.final_source, d.final_transform = ACCEPT, m.source, m.transform.to_dict()
            else:
                d.outcome = REJECT
            d.reasons = {"gate": "target has no measurement annotation; VISTA bypassed"}
            d.runtime_ms = (time.perf_counter() - t0) * 1e3
            return d
        if m.source not in self.sp:
            d.outcome = REJECT; d.reasons = {"source": f"hallucinated source attribute {m.source!r}"}
            d = self._try_alternative(d, m, used_sources)
            d.runtime_ms = (time.perf_counter() - t0) * 1e3
            return d
        tr = m.transform
        res = self._eval(m.target, m.source, tr)
        viol = self._violations(res)
        hard = [c for c in viol if c not in REPAIRABLE]
        if hard:
            d.outcome = REJECT
            self._record(d, res)
            d = self._try_alternative(d, m, used_sources)
        else:
            if viol and self.cfg.repair_conversion:
                new_tr = conversion_repair(self.sp[m.source], self.tp[m.target], tr)
                if new_tr is not None:
                    res2 = self._eval(m.target, m.source, new_tr)
                    if not self._violations(res2):
                        tr, res, d.repair = new_tr, res2, "conversion"
                        viol = []
            if viol:
                d.outcome = REJECT
                self._record(d, res)
            else:
                unmet = self._unmet(m.target, res)
                self._record(d, res)
                if unmet:
                    d.outcome, d.unmet_obligations = ABSTAIN, unmet
                else:
                    d.outcome = ACCEPT_REPAIRED if d.repair else ACCEPT
                    d.final_source, d.final_transform = m.source, tr.to_dict()
        d.runtime_ms = (time.perf_counter() - t0) * 1e3
        return d

    def _record(self, d: Decision, res: dict):
        d.statuses = {k: v[0] for k, v in res.items()}
        d.reasons = {k: v[1] for k, v in res.items() if v[0] in (VIOL, UNK)}

    def _try_alternative(self, d: Decision, m: Mapping, used: set) -> Decision:
        if not self.cfg.repair_alternative:
            return d
        cands = alternative_candidates(self.src, self.tgt.get(m.target), m, self.cfg.alt_k)
        qualified = []
        for c in cands:
            if c == m.source or c in used or c not in self.sp:
                continue
            tr = conversion_repair(self.sp[c], self.tp[m.target], Transform()) or Transform()
            res = self._eval(m.target, c, tr)
            extra = [k for k in ("C10_setpoint", "C4_pressure_ref") if res.get(k, ("NA",))[0] == UNK]
            # a repair overrides the proposer, so it must also be positively supported on the
            # actual/commanded and pressure-reference dimensions whenever the target defines them
            if not self._violations(res) and not self._unmet(m.target, res) and not extra:
                qualified.append((c, tr, res))
        if len(qualified) == 1 or (qualified and not self.cfg.unique_alternative):
            c, tr, res = qualified[0]
            d.outcome, d.repair, d.final_source, d.final_transform = ACCEPT_REPAIRED, "alternative", c, tr.to_dict()
            d.reasons = dict(d.reasons, alternative=f"replaced by {c!r}")
        elif len(qualified) > 1:
            d.reasons = dict(d.reasons, alternative=f"ambiguous: {len(qualified)} candidates qualify")
        return d

    # ------------------------------------------------------------------
    def run(self, mappings: list[Mapping]) -> list[Decision]:
        if self.cfg.order_independent:
            return self._run_order_independent(mappings)
        return self._run_sequential(mappings)

    def _run_order_independent(self, mappings: list[Mapping]) -> list[Decision]:
        """Two-pass, permutation-invariant variant (post-hoc, T2).
        Pass 1 decides every proposal without alternative repair. Every source emitted in pass 1 is reserved.
        Pass 2 tries alternative repair for the pass-1 rejections against that fixed reservation set; an
        alternative claimed by more than one target is withdrawn for all of them (REJECT)."""
        from collections import Counter
        no_alt = copy.copy(self.cfg); no_alt.repair_alternative = False
        saved, self.cfg = self.cfg, no_alt
        try:
            first = [self.decide(m, set()) for m in mappings]
        finally:
            self.cfg = saved
        used = {d.final_source for d in first if d.final_source}
        out = []
        for m, d in zip(mappings, first):
            hard = "source" in (d.reasons or {}) or any(st == VIOL and c not in REPAIRABLE for c, st in (d.statuses or {}).items())
            if d.outcome == REJECT and hard and self.cfg.repair_alternative and self.tp.get(m.target) is not None \
                    and not (self.cfg.applicability_gate and not self.measurement_target(m.target)):
                d = self._try_alternative(d, m, used - ({m.source} if m.source else set()))
            out.append(d)
        alt = Counter(d.final_source for d in out if d.repair == "alternative")
        for d in out:
            if d.repair == "alternative" and alt[d.final_source] > 1:
                d.outcome, d.final_source, d.final_transform, d.repair = REJECT, None, None, None
                d.reasons = dict(d.reasons, alternative="conflicting alternative withdrawn (order-independent mode)")
        return out

    def _run_sequential(self, mappings: list[Mapping]) -> list[Decision]:
        # sources accepted without repair are reserved so that alternative repair cannot reuse them
        used = set()
        prelim = {}
        for m in mappings:
            if m.source is not None and m.source in self.sp:
                res = self._eval(m.target, m.source, m.transform)
                if not self._violations(res):
                    used.add(m.source)
        out = []
        for m in mappings:
            dec = self.decide(m, used - ({m.source} if m.source else set()))
            if dec.final_source:
                used.add(dec.final_source)
            out.append(dec)
        return out
