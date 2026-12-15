"""Resolve one event model for both the state diagram and the transition matrix."""

from __future__ import annotations

from collections import defaultdict

from .common import MAX_FILE, Problem, clean_text, records, valid_name

STATUS = {"stay": "遷移なし", "unknown": "未確定", "outside": "対象外"}
ROUTING = {"exit", "entry", "points", "offset", "emphasis"}


def _fields(obj, allowed, where):
    unexpected = obj.keys() - allowed
    if unexpected:
        raise Problem(f"{where}: unknown field {min(unexpected)!r}")


def _index(data, key, fields):
    result = {}
    for item in records(data.get(key), key):
        name = valid_name(item.get("id"), f"{key}.id")
        _fields(item, {"id", "label"} | fields, f"{key}.{name}")
        if name in result:
            raise Problem(f"duplicate {key} id {name!r}")
        clean_text(item.get("label"), f"{key}.{name}.label", required=True)
        result[name] = item
    if not result:
        raise Problem(f"{key} must not be empty")
    return result


def _ref(item, key, choices, where):
    value = clean_text(item.get(key), f"{where}.{key}", required=True)
    if value not in choices:
        raise Problem(f"{where}: unknown {key} {value!r}")
    return value


class StateMachine:
    """Index definitions by ID. A child's rules replace a whole inherited event."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise Problem("stateMachine must be an object")
        _fields(data, {"states", "events", "initial", "transitions", "trace"}, "stateMachine")
        self.states = _index(
            data, "states", {"parent", "initial", "detail", "x", "y", "w", "h", "emphasis"}
        )
        self.events = _index(data, "events", set())
        shared = self.states.keys() & self.events.keys()
        if shared:
            raise Problem(f"duplicate state and event id {min(shared)!r}. Use distinct IDs for --label.")
        self.parents = {}
        for key, state in self.states.items():
            if "detail" in state:
                clean_text(state["detail"], f"{key}.detail", required=True)
            if "parent" in state:
                self.parents[key] = _ref(state, "parent", self.states, key)

        self.paths = {}
        for key in self.states:
            path = []
            current = key
            while current is not None:
                if current in path or len(path) > 128:
                    raise Problem(f"cyclic or too deeply nested state at {key!r}")
                path.append(current)
                current = self.parents.get(current)
            self.paths[key] = path

        self.initial = {}
        groups = set(self.parents.values())
        for key, item in [(None, data), *self.states.items()]:
            if key in groups or "initial" in item:
                child = _ref(item, "initial", self.states, key or "stateMachine")
                if self.parents.get(child) != key:
                    raise Problem(f"{key or 'stateMachine'}: initial {child!r} must be a direct child")
                self.initial[key] = child
        self.leaves = [key for key in self.states if key not in groups]
        self.rules = defaultdict(list)
        for i, rule in enumerate(records(data.get("transitions", []), "transitions")):
            self._add_rule(rule, f"transitions[{i}]")

        # Even just the empty mxCell and mxGeometry tags need over 64 bytes.
        # Reject impossible documents before expanding the Cartesian product.
        if len(self.leaves) * len(self.events) > MAX_FILE // 64:
            raise Problem("State matrix exceeds the draw.io input size limit. Split the model.")
        self.cells = {(s, e): self._resolve(s, e) for s in self.leaves for e in self.events}
        self.unknown = {
            key for key, cases in self.cells.items() if any(c.get("status") == "unknown" for c in cases)
        }
        self.trace = records(data.get("trace", []), "trace")
        for i, step in enumerate(self.trace):
            where = f"trace[{i}]"
            _fields(step, {"label", "application", "state"}, where)
            _ref(step, "state", self.leaves, where)
            for field in ("label", "application"):
                clean_text(step.get(field), f"{where}.{field}", required=True)

    def _add_rule(self, rule, where):
        source = _ref(rule, "source", self.states, where)
        event = _ref(rule, "event", self.events, where)
        where += f" ({source}, {event})"
        fields = {"source", "event", "guard"}
        if "target" in rule:
            _ref(rule, "target", self.states, where)
            fields |= {"target", "action"} | ROUTING
        else:
            status = _ref(rule, "status", STATUS, where)
            fields.add("status")
            if status == "stay":
                fields.add("action")
            elif status == "unknown":
                fields.add("note")
        _fields(rule, fields, where)
        for field in ("action", "guard", "note"):
            if field in rule:
                clean_text(rule[field], f"{where}.{field}", required=True)
        cases = self.rules[source, event]
        guard = rule.get("guard", "").strip()
        if cases and (not guard or any(c.get("guard", "").strip() in ("", guard) for c in cases)):
            raise Problem(f"{where}: alternatives require distinct, nonempty guards")
        cases.append(rule)

    def _resolve(self, state, event):
        """Nearest explicit definition wins. Never turn an omission into an intentional no-op."""
        for source in self.paths[state]:
            if (source, event) in self.rules:
                return self.rules[source, event]
        return [{"status": "unknown"}]

    def effective_rules(self):
        """Emit shared arrows once and omit rules overridden in every descendant."""
        active = {(cases[0].get("source"), event) for (_, event), cases in self.cells.items()}
        for key, cases in self.rules.items():
            if key in active:
                yield key, cases

    def destination(self, target):
        while target in self.initial:
            target = self.initial[target]
        return target

    def label(self, state):
        return self.states[state]["label"]

    def event_label(self, event):
        return self.events[event]["label"]
