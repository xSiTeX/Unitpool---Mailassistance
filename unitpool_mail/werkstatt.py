"""Werkstatt: Routinen als kleine Skripte, die Claude (oder ein Mensch) frei schreibt.

Die Skripte sehen aus wie Python, laufen aber nie als Python: Ein eigener Interpreter geht den Syntaxbaum durch und kennt
nur Rechnen, Bedingungen, Schleifen, Funktionen, Listen, Texte und die Bausteine unten. Kein import, kein Zugriff auf Dateien,
Netz, Python-Objekte oder Namen mit _ am Anfang. Dazu Grenzen für Schritte, Zeit, Listen- und Textgrößen.

Mails aus einem Skript werden erst nach einem fehlerfreien Lauf angelegt und gehen danach den normalen Weg:
Freigabe, Entwurf oder (nur von einem Admin freigegeben) autonom. Testmodus, Not-Aus und Tageslimits gelten wie immer.
Im Probelauf passiert gar nichts: er zeigt nur, was passieren würde."""
import ast
import difflib
import json
import re
import time
from datetime import datetime

from . import auth, calendar_, compose, db, plans, providers, recruit

D = 86400
STEPS = 300000           # Rechenschritte je Lauf
SECONDS = 20             # Zeit je Lauf (Bausteine mit Postfach-Zugriff eingerechnet)
MAX_LIST = 5000
MAX_STR = 50000
MAX_SOURCE = 30000
MAX_DEPTH = 40
MAX_OUTPUT = 200
MAX_THREADS = 200        # Verlaufs-Abfragen je Lauf (Postfach schonen)
MAX_TO = 20
EMAIL = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[A-Za-z]{2,}$")
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
TAKEN = ("sent", "draft", "pending", "approved", "claude")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ws_versions(
  id INTEGER PRIMARY KEY, routine_id INTEGER NOT NULL, source TEXT NOT NULL, wann TEXT, note TEXT, user_id INTEGER,
  user_name TEXT, created INTEGER);
CREATE INDEX IF NOT EXISTS ws_versions_r ON ws_versions(routine_id, id);
"""


def init():
    c = db.connect()
    try:
        c.executescript(SCHEMA)
    finally:
        c.close()


class ScriptError(Exception):
    def __init__(self, msg, line=None):
        super().__init__(msg)
        self.msg, self.line = msg, line

    def __str__(self):
        return ("Zeile %d: %s" % (self.line, self.msg)) if self.line else self.msg


# ---------------------------------------------------------------- Prüfen
ALLOWED = {
    "Module", "Expr", "Assign", "AugAssign", "If", "For", "While", "Break", "Continue", "Pass", "FunctionDef", "Return",
    "Lambda", "arguments", "arg", "Constant", "Name", "Load", "Store", "List", "Tuple", "Dict", "BinOp", "UnaryOp", "BoolOp",
    "Compare", "IfExp", "Call", "keyword", "Attribute", "Subscript", "Slice", "JoinedStr", "FormattedValue", "ListComp",
    "DictComp", "GeneratorExp", "comprehension",
    "Add", "Sub", "Mult", "Div", "FloorDiv", "Mod", "Pow", "USub", "UAdd", "Not", "And", "Or",
    "Eq", "NotEq", "Lt", "LtE", "Gt", "GtE", "In", "NotIn", "Is", "IsNot"}
WHY = {"Import": "import gibt es in der Werkstatt nicht. Alle Bausteine sind schon da (Liste unter „Bausteine“).",
       "ImportFrom": "import gibt es in der Werkstatt nicht. Alle Bausteine sind schon da (Liste unter „Bausteine“).",
       "ClassDef": "Klassen gibt es hier nicht, nimm Funktionen (def).",
       "Try": "try/except gibt es hier nicht. Fehler zeigt der Probelauf mit Zeilennummer.",
       "With": "with gibt es hier nicht.", "Global": "global gibt es hier nicht: Funktionen geben Werte mit return zurück.",
       "Nonlocal": "nonlocal gibt es hier nicht.", "Delete": "del gibt es hier nicht.", "Raise": "raise gibt es hier nicht.",
       "Set": "Mengen gibt es hier nicht, nimm eine Liste.", "SetComp": "Mengen gibt es hier nicht, nimm eine Liste.",
       "Starred": "*args gibt es hier nicht.", "NamedExpr": ":= gibt es hier nicht.", "Yield": "yield gibt es hier nicht.",
       "AsyncFunctionDef": "async gibt es hier nicht.", "Await": "await gibt es hier nicht.", "Match": "match gibt es hier nicht, nimm if/elif."}


SYNTAX = [("expected ':'", "Am Zeilenende fehlt ein Doppelpunkt."), ("unexpected indent", "Diese Zeile ist zu weit eingerückt."),
          ("expected an indented block", "Nach dem Doppelpunkt muss die nächste Zeile eingerückt sein (4 Leerzeichen)."),
          ("unindent does not match", "Die Einrückung passt zu keiner Zeile darüber."),
          ("unterminated string", "Ein Text ist nicht geschlossen (Anführungszeichen fehlt)."),
          ("unterminated triple-quoted", "Ein Text mit drei Anführungszeichen ist nicht geschlossen."),
          ("was never closed", "Eine Klammer ist nicht geschlossen."), ("unmatched", "Eine Klammer zu viel."),
          ("does not match opening parenthesis", "Die Klammern passen nicht zusammen."),
          ("Perhaps you forgot a comma", "Vermutlich fehlt ein Komma."), ("invalid character", "Ungültiges Zeichen (z. B. typografische Anführungszeichen „ “ statt \")."),
          ("cannot assign to", "Dorthin kann man nichts zuweisen (= statt == bei Vergleichen?)."), ("Did you mean '=='", "Für Vergleiche == statt = schreiben."),
          ("inconsistent use of tabs", "Tabs und Leerzeichen gemischt: nur Leerzeichen zum Einrücken."), ("invalid syntax", "Ungültige Schreibweise.")]


def _syntax_text(msg):
    for key, text in SYNTAX:
        if key.lower() in msg.lower():
            return text
    return "Schreibfehler im Skript (%s)." % (msg or "ungültig")


def parse(source):
    """Skript lesen und prüfen. Wirft ScriptError mit Zeilennummer."""
    source = (source or "").replace("\r\n", "\n")
    if not source.strip():
        raise ScriptError("Das Skript ist leer.")
    if len(source) > MAX_SOURCE:
        raise ScriptError("Das Skript ist zu lang (höchstens %d Zeichen)." % MAX_SOURCE)
    try:
        tree = ast.parse(source, mode="exec")
    except SyntaxError as e:
        raise ScriptError(_syntax_text(e.msg or ""), e.lineno)
    for node in ast.walk(tree):
        kind = type(node).__name__
        line = getattr(node, "lineno", None)
        if kind not in ALLOWED:
            raise ScriptError(WHY.get(kind, "„%s“ ist in der Werkstatt nicht erlaubt." % kind), line)
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ScriptError("Namen mit _ am Anfang sind gesperrt.", line)
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise ScriptError("Namen mit _ am Anfang sind gesperrt.", line)
        if isinstance(node, ast.arguments) and (node.vararg or node.kwarg or node.kwonlyargs or node.posonlyargs):
            raise ScriptError("Funktionen hier nur mit einfachen Parametern (ohne *args, **kwargs).", line)
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise ScriptError("Dekoratoren gibt es hier nicht.", line)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("_"):
            raise ScriptError("Namen mit _ am Anfang sind gesperrt.", line)
    return tree


# ---------------------------------------------------------------- Werte
class Rec(dict):
    """Datensatz aus einem Baustein: Felder als k.name oder k["name"]."""


class Func:
    def __init__(self, name, params, defaults, body, scope, expr=False):
        self.name, self.params, self.defaults, self.body, self.scope, self.expr = name, params, defaults, body, scope, expr


class Native:
    def __init__(self, fn, name, takes_interp=False):
        self.fn, self.name, self.takes_interp = fn, name, takes_interp


class Method:
    def __init__(self, fn, name):
        self.fn, self.name = fn, name


class Scope:
    __slots__ = ("vars", "parent")

    def __init__(self, parent=None):
        self.vars, self.parent = {}, parent

    def find(self, name):
        s = self
        while s is not None:
            if name in s.vars:
                return s.vars
            s = s.parent
        return None


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, value):
        self.value = value


SAFE_STR = {"lower", "upper", "strip", "lstrip", "rstrip", "startswith", "endswith", "split", "replace", "join", "title",
            "capitalize", "count", "find", "isdigit", "splitlines", "zfill"}
SAFE_LIST = {"append", "count", "index", "insert", "pop", "remove", "reverse", "extend"}
SAFE_DICT = {"get", "keys", "values", "items"}
VALUE_TYPES = (type(None), bool, int, float, str, list, tuple, dict, Rec, Func, Native, Method)


def _check_size(v):
    if isinstance(v, str) and len(v) > MAX_STR:
        raise ScriptError("Text zu lang (höchstens %d Zeichen)." % MAX_STR)
    if isinstance(v, (list, tuple, dict)) and len(v) > MAX_LIST:
        raise ScriptError("Liste zu lang (höchstens %d Einträge)." % MAX_LIST)
    if isinstance(v, int) and not isinstance(v, bool) and abs(v) > 10 ** 30:
        raise ScriptError("Zahl zu groß.")
    return v


def _typename(v):
    return {type(None): "nichts (None)", bool: "Ja/Nein", int: "Zahl", float: "Zahl", str: "Text", list: "Liste",
            tuple: "Liste", dict: "Wörterbuch", Rec: "Datensatz"}.get(type(v), "Funktion")


class Interp:
    def __init__(self, natives, steps=STEPS, seconds=SECONDS):
        self.natives = natives
        self.limit, self.steps, self.depth = steps, 0, 0
        self.deadline = time.monotonic() + seconds
        self.seconds = seconds
        self.output = []

    # -- Grenzen
    def tick(self, n=1):
        self.steps += n
        if self.steps > self.limit:
            raise ScriptError("Das Skript rechnet zu lange (mehr als %d Schritte). Schleifen prüfen." % self.limit)
        if self.steps % 256 < n and time.monotonic() > self.deadline:
            raise ScriptError("Das Skript braucht zu lange (über %d Sekunden)." % self.seconds)

    def run(self, tree):
        g = Scope()
        try:
            self.block(tree.body, g)
        except _Return:
            pass
        except (_Break, _Continue):
            raise ScriptError("break/continue nur in Schleifen.")
        return g

    def block(self, body, env):
        for st in body:
            self.stmt(st, env)

    def stmt(self, node, env):
        self.tick()
        try:
            return getattr(self, "s_" + type(node).__name__)(node, env)
        except (_Break, _Continue, _Return):
            raise
        except ScriptError as e:
            if e.line is None:
                e.line = getattr(node, "lineno", None)
            raise
        except RecursionError:
            raise ScriptError("Zu tief verschachtelt (Funktion ruft sich zu oft selbst auf).", getattr(node, "lineno", None))
        except Exception as e:     # noqa: BLE001 – jeder Python-Fehler wird zu einer verständlichen Meldung
            raise ScriptError(_explain(e), getattr(node, "lineno", None))

    # -- Anweisungen
    def s_Expr(self, n, env):
        self.ev(n.value, env)

    def s_Pass(self, n, env):
        pass

    def s_Break(self, n, env):
        raise _Break()

    def s_Continue(self, n, env):
        raise _Continue()

    def s_Return(self, n, env):
        raise _Return(self.ev(n.value, env) if n.value else None)

    def s_Assign(self, n, env):
        v = self.ev(n.value, env)
        for t in n.targets:
            self.assign(t, v, env)

    def s_AugAssign(self, n, env):
        cur = self.ev(ast.Name(id=n.target.id, ctx=ast.Load()), env) if isinstance(n.target, ast.Name) else \
            self.ev(ast.Subscript(value=n.target.value, slice=n.target.slice, ctx=ast.Load()), env)
        self.assign(n.target, self.binop(n.op, cur, self.ev(n.value, env)), env)

    def assign(self, t, v, env):
        if isinstance(t, ast.Name):
            if t.id in self.natives:
                raise ScriptError("„%s“ ist ein Baustein und kann nicht überschrieben werden." % t.id)
            env.vars[t.id] = v
        elif isinstance(t, ast.Subscript):
            obj = self.ev(t.value, env)
            key = self.ev(t.slice, env)
            if isinstance(obj, list):
                obj[key] = v
            elif isinstance(obj, dict):
                obj[key] = v
                _check_size(obj)
            else:
                raise ScriptError("In %s kann man nichts eintragen." % _typename(obj))
        elif isinstance(t, (ast.Tuple, ast.List)):
            vals = list(self.iterate(v))
            if len(vals) != len(t.elts):
                raise ScriptError("Aufteilen: %d Namen, aber %d Werte." % (len(t.elts), len(vals)))
            for sub, val in zip(t.elts, vals):
                self.assign(sub, val, env)
        else:
            raise ScriptError("Dorthin kann man nichts zuweisen.")

    def s_If(self, n, env):
        self.block(n.body if self.truth(self.ev(n.test, env)) else n.orelse, env)

    def s_For(self, n, env):
        broke = False
        for item in self.iterate(self.ev(n.iter, env)):
            self.tick()
            self.assign(n.target, item, env)
            try:
                self.block(n.body, env)
            except _Break:
                broke = True
                break
            except _Continue:
                continue
        if not broke:
            self.block(n.orelse, env)

    def s_While(self, n, env):
        broke = False
        while self.truth(self.ev(n.test, env)):
            self.tick()
            try:
                self.block(n.body, env)
            except _Break:
                broke = True
                break
            except _Continue:
                continue
        if not broke:
            self.block(n.orelse, env)

    def s_FunctionDef(self, n, env):
        if n.name in self.natives:
            raise ScriptError("„%s“ ist ein Baustein und kann nicht überschrieben werden." % n.name)
        env.vars[n.name] = self.make_func(n.name, n.args, n.body, env, False)

    def make_func(self, name, args, body, env, expr):
        names = [a.arg for a in args.args]
        defaults = [self.ev(d, env) for d in args.defaults]
        return Func(name, names, dict(zip(names[len(names) - len(defaults):], defaults)), body, env, expr)

    # -- Ausdrücke
    def ev(self, node, env):
        self.tick()
        return getattr(self, "e_" + type(node).__name__)(node, env)

    def e_Constant(self, n, env):
        if not isinstance(n.value, (type(None), bool, int, float, str)):
            raise ScriptError("Diesen Wert gibt es hier nicht.")
        return n.value

    def e_Name(self, n, env):
        where = env.find(n.id)
        if where is not None:
            return where[n.id]
        if n.id in self.natives:
            return self.natives[n.id]
        known = list(self.natives) + list(_all_names(env))
        close = difflib.get_close_matches(n.id, known, 1, 0.75)
        raise ScriptError("„%s“ kennt das Skript nicht.%s" % (n.id, " Meintest du „%s“?" % close[0] if close else ""))

    def e_List(self, n, env):
        return _check_size([self.ev(e, env) for e in n.elts])

    def e_Tuple(self, n, env):
        return tuple(self.ev(e, env) for e in n.elts)

    def e_Dict(self, n, env):
        out = {}
        for k, v in zip(n.keys, n.values):
            if k is None:
                raise ScriptError("**-Entpacken gibt es hier nicht.")
            out[self.ev(k, env)] = self.ev(v, env)
        return _check_size(out)

    def e_IfExp(self, n, env):
        return self.ev(n.body if self.truth(self.ev(n.test, env)) else n.orelse, env)

    def e_BoolOp(self, n, env):
        v = None
        for e in n.values:
            v = self.ev(e, env)
            if isinstance(n.op, ast.And) and not self.truth(v):
                return v
            if isinstance(n.op, ast.Or) and self.truth(v):
                return v
        return v

    def e_UnaryOp(self, n, env):
        v = self.ev(n.operand, env)
        if isinstance(n.op, ast.Not):
            return not self.truth(v)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            raise ScriptError("Vorzeichen geht nur bei Zahlen.")
        return -v if isinstance(n.op, ast.USub) else +v

    def e_BinOp(self, n, env):
        return self.binop(n.op, self.ev(n.left, env), self.ev(n.right, env))

    def binop(self, op, a, b):
        if isinstance(op, ast.Mult) and (isinstance(a, (str, list, tuple)) or isinstance(b, (str, list, tuple))):
            seq, k = (a, b) if isinstance(a, (str, list, tuple)) else (b, a)
            if not isinstance(k, int) or len(seq) * max(k, 0) > (MAX_STR if isinstance(seq, str) else MAX_LIST):
                raise ScriptError("Ergebnis wäre zu groß.")
        if isinstance(op, ast.Pow) and (not isinstance(b, (int, float)) or abs(b) > 64 or abs(a) > 10 ** 6):
            raise ScriptError("Potenz zu groß.")
        if isinstance(op, ast.Mod) and isinstance(a, str):
            if not isinstance(b, (tuple, int, float, str)) or (isinstance(b, tuple) and not all(isinstance(x, (int, float, str, type(None))) for x in b)):
                raise ScriptError("Text mit % nur mit Zahlen oder Texten füllen.")
        f = {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b,
             ast.FloorDiv: lambda: a // b, ast.Mod: lambda: a % b, ast.Pow: lambda: a ** b}.get(type(op))
        if f is None:
            raise ScriptError("Diese Rechenart gibt es hier nicht.")
        if isinstance(op, ast.Add) and isinstance(a, (str, list)) and isinstance(b, type(a)) and len(a) + len(b) > (MAX_STR if isinstance(a, str) else MAX_LIST):
            raise ScriptError("Ergebnis wäre zu groß.")
        return _check_size(f())

    def e_Compare(self, n, env):
        left = self.ev(n.left, env)
        for op, rnode in zip(n.ops, n.comparators):
            right = self.ev(rnode, env)
            ok = {ast.Eq: lambda: left == right, ast.NotEq: lambda: left != right, ast.Lt: lambda: left < right,
                  ast.LtE: lambda: left <= right, ast.Gt: lambda: left > right, ast.GtE: lambda: left >= right,
                  ast.In: lambda: left in right, ast.NotIn: lambda: left not in right,
                  ast.Is: lambda: left is right, ast.IsNot: lambda: left is not right}[type(op)]()
            if not ok:
                return False
            left = right
        return True

    def e_JoinedStr(self, n, env):
        parts = []
        for v in n.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
                continue
            val = self.ev(v.value, env)
            if v.conversion not in (-1, None) and v.conversion != ord("s"):
                val = str(val)
            spec = self.e_JoinedStr(v.format_spec, env) if v.format_spec else ""
            if spec and not isinstance(val, (int, float, str)):
                raise ScriptError("Formatangabe nur bei Zahlen und Texten.")
            parts.append(format(val, spec) if spec else _text(val))
        return _check_size("".join(parts))

    def e_Subscript(self, n, env):
        obj = self.ev(n.value, env)
        if isinstance(n.slice, ast.Slice):
            s = n.slice
            idx = slice(self.ev(s.lower, env) if s.lower else None, self.ev(s.upper, env) if s.upper else None,
                        self.ev(s.step, env) if s.step else None)
        else:
            idx = self.ev(n.slice, env)
        if not isinstance(obj, (list, tuple, str, dict)):
            raise ScriptError("%s hat keine Einträge." % _typename(obj))
        try:
            return obj[idx]
        except KeyError:
            raise ScriptError("Feld „%s“ gibt es nicht%s." % (idx, " (vorhanden: %s)" % ", ".join(map(str, list(obj)[:25])) if isinstance(obj, dict) else ""))
        except IndexError:
            raise ScriptError("Eintrag %s gibt es nicht (Liste hat %d)." % (idx, len(obj)))

    def e_Slice(self, n, env):
        raise ScriptError("Ausschnitt nur in eckigen Klammern.")

    def e_Attribute(self, n, env):
        obj = self.ev(n.value, env)
        name = n.attr
        if isinstance(obj, Rec):
            if name in obj:
                return obj[name]
            if name in SAFE_DICT:
                return Method(getattr(obj, name), name)
            raise ScriptError("Feld „%s“ gibt es nicht. Vorhanden: %s." % (name, ", ".join(list(obj)[:30])))
        if isinstance(obj, str) and name in SAFE_STR:
            return Method(getattr(obj, name), name)
        if isinstance(obj, list) and name in SAFE_LIST:
            return Method(getattr(obj, name), name)
        if isinstance(obj, dict) and name in SAFE_DICT:
            return Method(getattr(obj, name), name)
        raise ScriptError("%s hat kein „.%s“." % (_typename(obj), name))

    def e_Lambda(self, n, env):
        return self.make_func("lambda", n.args, n.body, env, True)

    def e_Call(self, n, env):
        fn = self.ev(n.func, env)
        args = [self.ev(a, env) for a in n.args]
        kwargs = {}
        for k in n.keywords:
            if k.arg is None:
                raise ScriptError("**-Entpacken gibt es hier nicht.")
            kwargs[k.arg] = self.ev(k.value, env)
        return self.call(fn, args, kwargs)

    def call(self, fn, args, kwargs=None):
        kwargs = kwargs or {}
        self.tick(5)
        if isinstance(fn, Func):
            return self.call_func(fn, args, kwargs)
        if isinstance(fn, Native):
            try:
                res = fn.fn(self, *args, **kwargs) if fn.takes_interp else fn.fn(*args, **kwargs)
            except TypeError as e:
                raise ScriptError("%s(): %s" % (fn.name, _explain(e)))
            if time.monotonic() > self.deadline:
                raise ScriptError("Das Skript braucht zu lange (über %d Sekunden)." % self.seconds)
            return _check_size(res)
        if isinstance(fn, Method):
            if fn.name == "join" and args and not all(isinstance(x, str) for x in self.iterate(args[0])):
                raise ScriptError("join() braucht eine Liste von Texten (Zahlen vorher mit str() umwandeln).")
            res = fn.fn(*args, **kwargs)
            owner = getattr(fn.fn, "__self__", None)
            if isinstance(owner, (list, dict)):
                _check_size(owner)
            if isinstance(res, (dict, list)) and not isinstance(res, Rec):
                return _check_size(res)
            if not isinstance(res, VALUE_TYPES):      # dict.keys()/values()/items() und Ähnliches als Liste
                return _check_size(list(res))
            return _check_size(res)
        raise ScriptError("%s kann man nicht aufrufen." % _typename(fn))

    def call_func(self, fn, args, kwargs):
        if len(args) > len(fn.params):
            raise ScriptError("%s() hat nur %d Parameter." % (fn.name, len(fn.params)))
        local = Scope(fn.scope)
        for name, val in zip(fn.params, args):
            local.vars[name] = val
        for k, v in kwargs.items():
            if k not in fn.params:
                raise ScriptError("%s() kennt den Parameter „%s“ nicht." % (fn.name, k))
            local.vars[k] = v
        for name in fn.params:
            if name not in local.vars:
                if name not in fn.defaults:
                    raise ScriptError("%s(): Wert für „%s“ fehlt." % (fn.name, name))
                local.vars[name] = fn.defaults[name]
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ScriptError("Zu tief verschachtelt (Funktion ruft sich zu oft selbst auf).")
        try:
            if fn.expr:
                return self.ev(fn.body, local)
            try:
                self.block(fn.body, local)
            except _Return as r:
                return r.value
            return None
        finally:
            self.depth -= 1

    def comp(self, gens, env, emit):
        def loop(i, scope):
            if i == len(gens):
                emit(scope)
                return
            g = gens[i]
            for item in self.iterate(self.ev(g.iter, scope)):
                self.tick()
                self.assign(g.target, item, scope)
                if all(self.truth(self.ev(c, scope)) for c in g.ifs):
                    loop(i + 1, scope)
        loop(0, Scope(env))

    def e_ListComp(self, n, env):
        out = []
        self.comp(n.generators, env, lambda s: (out.append(self.ev(n.elt, s)), _check_size(out)))
        return out

    e_GeneratorExp = e_ListComp

    def e_DictComp(self, n, env):
        out = {}

        def put(s):
            out[self.ev(n.key, s)] = self.ev(n.value, s)
            _check_size(out)
        self.comp(n.generators, env, put)
        return out

    # -- Hilfen
    def truth(self, v):
        return bool(v)

    def iterate(self, v):
        if isinstance(v, dict):
            return list(v.keys())
        if isinstance(v, (list, tuple, str)):
            return list(v)
        raise ScriptError("Über %s kann man nicht laufen (for braucht eine Liste)." % _typename(v))


def _all_names(env):
    s = env
    while s is not None:
        yield from s.vars
        s = s.parent


def _text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ja" if v else "nein"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (Func, Native, Method)):
        return "<Funktion>"
    return str(v)


def _explain(e):
    if isinstance(e, ZeroDivisionError):
        return "Teilen durch null."
    if isinstance(e, TypeError):
        msg = str(e)
        if "not supported between" in msg or "unsupported operand" in msg or "can only concatenate" in msg:
            return "Diese Werte passen nicht zusammen (z. B. Text + Zahl: Zahl vorher mit str() umwandeln)."
        if "argument" in msg:
            return "Falsche Anzahl oder Art der Angaben (%s)." % msg
        return "Falsche Art von Wert (%s)." % msg
    if isinstance(e, ValueError):
        return "Ungültiger Wert (%s)." % e
    if isinstance(e, (KeyError, IndexError)):
        return "Eintrag %s gibt es nicht." % e
    if isinstance(e, (recruit.RecruitError, compose.TemplateError, providers.ProviderError, calendar_.CalendarError)):
        return str(e)
    return "Fehler: %s" % e


# ---------------------------------------------------------------- Bausteine
BAUSTEINE = [
    ("Zeit", [
        ("jetzt()", "Zeitpunkt jetzt (Sekunden). Alle Zeitangaben der Bausteine sind solche Zeitpunkte."),
        ("heute()", "Datum heute als Text, z. B. \"2026-12-18\"."),
        ("wochentag(zeit=None)", "\"Mo\" … \"So\" (ohne Angabe: heute)."),
        ("datum(zeit)", "\"18.12.2026\".  uhrzeit(zeit): \"14:30\"."),
        ("tage_seit(zeit) / tage_bis(zeit)", "Ganze Tage seit bzw. bis zu einem Zeitpunkt."),
        ("zeit(text)", "Text wie \"2026-12-24\", \"24.12.2026\" oder \"24.12.2026 10:00\" als Zeitpunkt."),
    ]),
    ("Recruiting", [
        ("pipeline(phase=None, auftrag=None, seit_tagen=None)",
         "Ein Eintrag je Kandidat und Auftrag: kandidat_id, name, vorname, nachname, email, auftrag_id, auftrag, kunde, kunde_id, "
         "ansprechpartner, ansprechpartner_email, phase, phase_name, seit_tagen (in dieser Phase), notiz. "
         "Phasen: " + ", ".join(recruit.STAGE_LABEL)),
        ("kandidaten(status=None, stadt=None, suche=None)",
         "Kandidaten: id, name, vorname, nachname, email, telefon, stadt, position, arbeitgeber, skills, status, quelle, verfuegbar."),
        ("auftraege(status=\"offen\")", "Aufträge: id, titel, kunde, kunde_id, stadt, status, ansprechpartner, ansprechpartner_email, kandidaten (Anzahl)."),
        ("kunden(status=None)", "Kunden: id, name, stadt, branche, status, kontakte (Liste mit name, email, position)."),
    ]),
    ("Postfach (nur lesen)", [
        ("gesendet(tage=30, an=None, betreff=None)",
         "Gesendete Mails: id, an, an_name, alle_an, betreff, datum, tage_her, verlauf. an/betreff filtern (enthält)."),
        ("posteingang(kategorie=None, tage=14, ungelesen=None, suche=None)",
         "Eingegangene Mails (sortiert): id, von, von_name, betreff, vorschau, kategorie, datum, tage_her, gelesen, verlauf. "
         "Kategorien: bewerbung, kandidat, kunde, termin, rechnung, intern, sonstiges, benachrichtigung, newsletter."),
        ("antwort_da(mail)", "True, wenn auf eine gesendete Mail eine echte Antwort kam (Newsletter und Abwesenheitsnotizen zählen nicht)."),
        ("verlauf(mail)", "Nachrichten im Verlauf: richtung (\"rein\"/\"raus\"), von, betreff, datum, text (gekürzt)."),
    ]),
    ("Team und Kalender", [
        ("termine(tage=7, person=None)", "Termine der nächsten Tage: id, titel, beginn, ende, ort, art, teilnehmer (Namen)."),
        ("team()", "Personen: name, email, rolle."),
        ("vorlagen()", "Namen der Mail-Vorlagen."),
    ]),
    ("Aktionen (passieren erst nach einem fehlerfreien Lauf)", [
        ("mail(an, betreff=None, text=None, vorlage=None, antwort_auf=None, erneut_nach_tagen=None, felder=None)",
         "Mail vorbereiten. an: Adresse, Datensatz mit email (z. B. aus pipeline) oder Liste. text = nur Hauptteil; Anrede, Gruß, "
         "Signatur und DIN 5008 setzt die Software. Oder vorlage = Name einer Vorlage. antwort_auf = Mail aus gesendet/posteingang "
         "(Antwort im selben Verlauf). Dieselbe Adresse mit demselben Betreff bekommt aus dieser Routine nur einmal Post, außer mit "
         "erneut_nach_tagen. Gesperrte Kandidaten und Kontakte ohne Erinnerungen werden übersprungen. Gibt True/False zurück."),
        ("mail_claude(an, anweisung, betreff=None, antwort_auf=None)", "Wie mail, aber den Text schreibt Claude nach der Anweisung (Claude-Aufgabe)."),
        ("schon_geschrieben(an, tage=None, betreff=None)", "True, wenn diese Routine der Adresse schon geschrieben hat (optional: in den letzten N Tagen, Betreff enthält)."),
        ("melden(text)", "Zeile für den Bericht an dich (Glocke). Mehrere melden() ergeben einen Bericht je Lauf."),
        ("notiz(kandidat, text)", "Notiz im Verlauf eines Kandidaten (Datensatz oder Nummer)."),
        ("ausgabe(...)", "Nur zum Ausprobieren: zeigt Werte im Probelauf und im Lauf-Protokoll (auch print)."),
    ]),
    ("Python-Grundlagen", [
        ("if/elif/else, for, while, def, return, lambda, Listen, f\"…\"-Texte", "Wie in Python. Kein import, kein try, keine Klassen."),
        ("len, min, max, sum, sorted, range, enumerate, zip, any, all, abs, round, int, float, str, bool, list, dict", "Wie in Python."),
        ("ereignis", "Bei Routinen mit Auslöser „Ereignis“: Datensatz mit art (\"phase\" oder \"mail\"), bei Phase auch phase, kandidat_id, auftrag_id. Sonst None."),
    ]),
]

BEISPIEL = '''# Kandidaten im Interview: 3 Tage nach dem Gespräch ein Zwischenstand, höchstens zweimal
for p in pipeline(phase="interview"):
    if p.seit_tagen < 3 or not p.email:
        continue
    if schon_geschrieben(p.email, tage=7):
        continue
    mail(p, betreff=f"Zwischenstand: {p.auftrag}",
         text=f"ich wollte Ihnen kurz Bescheid geben: Ihr Gespräch bei {p.kunde} ist angekommen, "
              f"wir warten noch auf die Rückmeldung und melden uns, sobald wir etwas hören.",
         erneut_nach_tagen=7)
    melden(f"{p.name}: Zwischenstand vorbereitet ({p.seit_tagen} Tage im Interview)")
'''


def reference_text():
    """Kurze Liste aller Bausteine (für Claude und die Seite)."""
    out = []
    for title, items in BAUSTEINE:
        out.append("## " + title)
        out += ["- %s: %s" % (sig, desc) for sig, desc in items]
    return "\n".join(out)


class Ctx:
    """Alles, was ein Lauf über die Bausteine sammelt. Ausgeführt wird erst am Ende (commit)."""

    def __init__(self, routine, user, provider, now, dry, room, event=None):
        self.routine, self.user, self.now, self.dry, self.room = routine, user, now, dry, room
        self.p = provider or providers.get()
        self.mailbox = routine.get("mailbox") or (user or {}).get("mailbox") or (user or {}).get("email") or ""
        self.event = event
        self.mails, self.skipped, self.report, self.notes = [], [], [], []
        self.threads, self.settings = {}, db.settings()


def _rec(**kw):
    return Rec(kw)


def _ts_arg(v, name="zeit"):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ScriptError("%s: Zeitpunkt oder Datumstext erwartet." % name)
    if isinstance(v, str):
        return _parse_time(v)
    return int(v)


def _parse_time(text):
    t = (text or "").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return int(datetime.strptime(t, fmt).timestamp())
        except ValueError:
            pass
    raise ScriptError("Datum „%s“ bitte als 2026-12-24, 24.12.2026 oder 24.12.2026 10:00." % t)


def _need(user, perm, what):
    if user and not auth.has(user, perm):
        raise ScriptError("%s: Dafür fehlt die Berechtigung „%s“." % (what, perm))


def _contains(hay, needle):
    return (needle or "").lower() in (hay or "").lower()


def _recipients(an):
    """an → Liste (name, email). Erlaubt Adresse, Datensatz mit email und Listen davon."""
    items = an if isinstance(an, (list, tuple)) else [an]
    out = []
    for x in items:
        if isinstance(x, dict):
            email, name = x.get("email") or "", x.get("name") or ""
        elif isinstance(x, str):
            email, name = x, ""
        else:
            raise ScriptError("an: Adresse oder Datensatz mit email erwartet, nicht %s." % _typename(x))
        email = email.strip().lower()
        if not EMAIL.match(email):
            raise ScriptError("„%s“ ist keine gültige Mail-Adresse." % email)
        if email not in [e for _, e in out]:
            out.append((name.strip(), email))
    if not out:
        raise ScriptError("an: keine Adresse.")
    if len(out) > MAX_TO:
        raise ScriptError("Höchstens %d Empfänger je Mail." % MAX_TO)
    return out


def _blocked(email):
    if db.one("SELECT id FROM rc_candidates WHERE lower(email)=? AND status='gesperrt'", (email,)):
        return "Kandidat ist auf „Nicht kontaktieren“"
    if db.one("SELECT email FROM contacts WHERE lower(email)=? AND no_reminders=1", (email,)):
        return "Kontakt bekommt keine automatischen Mails"
    return None


def _written(ctx, email, days=None, subject=None, exact=False):
    for m in ctx.mails:
        if email in [e for _, e in m["to"]] and (not subject or (m["subject"] == subject if exact else _contains(m["subject"], subject))):
            return True
    rid = ctx.routine.get("id")
    if not rid:
        return False
    sql = "SELECT subject FROM outbox WHERE routine_id=? AND status IN (%s) AND lower(to_json) LIKE ?" % ",".join("?" * len(TAKEN))
    args = [rid, *TAKEN, '%%"%s"%%' % email]
    if days:
        sql += " AND created>=?"
        args.append(int(ctx.now - float(days) * D))
    for r in db.q(sql, args):
        if not subject or ((r["subject"] or "") == subject if exact else _contains(r["subject"], subject)):
            return True
    return False


def _mail_rec(m, ctx, incoming=False):
    to = m.get("to") or []
    r = _rec(id=m["id"], betreff=m.get("subject") or "", datum=int(m.get("at") or 0),
             tage_her=int((ctx.now - (m.get("at") or ctx.now)) // D), verlauf=m.get("conversation_id") or "")
    if incoming:
        r.update(von=m.get("from_email") or "", von_name=m.get("from_name") or "")
    else:
        r.update(an=to[0][1] if to else "", an_name=to[0][0] if to else "", alle_an=[e for _, e in to])
    return r


def _thread(ctx, mail):
    if not isinstance(mail, dict) or not mail.get("verlauf"):
        raise ScriptError("Erwartet eine Mail aus gesendet() oder posteingang().")
    conv = mail["verlauf"]
    if conv not in ctx.threads:
        if len(ctx.threads) >= MAX_THREADS:
            raise ScriptError("Höchstens %d Verläufe je Lauf abfragen (Postfach schonen)." % MAX_THREADS)
        ctx.threads[conv] = ctx.p.thread(ctx.mailbox, conv)
    return ctx.threads[conv]


def natives(ctx):
    """Die Bausteine für einen Lauf. Lesen geht sofort, Aktionen werden in ctx gesammelt."""
    u = ctx.user

    def jetzt():
        return int(ctx.now)

    def heute():
        return datetime.fromtimestamp(ctx.now).strftime("%Y-%m-%d")

    def wochentag(zeit=None):
        return WD[datetime.fromtimestamp(_ts_arg(zeit) if zeit is not None else ctx.now).weekday()]

    def datum(zeit):
        return datetime.fromtimestamp(_ts_arg(zeit)).strftime("%d.%m.%Y")

    def uhrzeit(zeit):
        return datetime.fromtimestamp(_ts_arg(zeit)).strftime("%H:%M")

    def tage_seit(zeit):
        return int((ctx.now - _ts_arg(zeit)) // D)

    def tage_bis(zeit):
        return int((_ts_arg(zeit) - ctx.now) // D)

    def zeit(text):
        return _parse_time(text)

    def pipeline(phase=None, auftrag=None, seit_tagen=None):
        _need(u, "datenbank", "pipeline")
        if phase and phase not in recruit.STAGE_LABEL:
            raise ScriptError("Phase „%s“ gibt es nicht. Phasen: %s." % (phase, ", ".join(recruit.STAGE_LABEL)))
        sql = ("SELECT p.*, c.first_name, c.last_name, c.email, j.title, j.company_id, co.name AS company, ct.name AS contact, "
               "ct.email AS contact_email FROM rc_pipeline p JOIN rc_candidates c ON c.id=p.candidate_id "
               "JOIN rc_jobs j ON j.id=p.job_id LEFT JOIN rc_companies co ON co.id=j.company_id "
               "LEFT JOIN rc_contacts ct ON ct.id=j.contact_id WHERE 1=1")
        args = []
        if phase:
            sql += " AND p.stage=?"
            args.append(phase)
        if auftrag is not None:
            if isinstance(auftrag, dict):
                auftrag = auftrag.get("id") or auftrag.get("auftrag_id")
            if isinstance(auftrag, str) and not auftrag.isdigit():
                sql += " AND lower(j.title) LIKE ?"
                args.append("%" + auftrag.lower() + "%")
            else:
                sql += " AND p.job_id=?"
                args.append(int(auftrag))
        out = []
        for r in db.q(sql + " ORDER BY p.updated LIMIT %d" % MAX_LIST, args):
            days = int((ctx.now - (r["updated"] or r["created"] or ctx.now)) // D)
            if seit_tagen is not None and days < int(seit_tagen):
                continue
            out.append(_rec(kandidat_id=r["candidate_id"], name=("%s %s" % (r["first_name"] or "", r["last_name"])).strip(),
                            vorname=r["first_name"] or "", nachname=r["last_name"], email=(r["email"] or "").lower(),
                            auftrag_id=r["job_id"], auftrag=r["title"], kunde=r["company"] or "", kunde_id=r["company_id"],
                            ansprechpartner=r["contact"] or "", ansprechpartner_email=(r["contact_email"] or "").lower(),
                            phase=r["stage"], phase_name=recruit.STAGE_LABEL.get(r["stage"], r["stage"]), seit_tagen=days,
                            notiz=r["note"] or ""))
        return out

    def kandidaten(status=None, stadt=None, suche=None):
        _need(u, "datenbank", "kandidaten")
        out = []
        for c in db.q("SELECT * FROM rc_candidates ORDER BY last_name LIMIT %d" % MAX_LIST):
            if status and c["status"] != status:
                continue
            if stadt and not _contains(c["city"], stadt):
                continue
            if suche and not any(_contains(c[k], suche) for k in ("first_name", "last_name", "position", "skills", "employer", "city")):
                continue
            out.append(_rec(id=c["id"], name=("%s %s" % (c["first_name"] or "", c["last_name"])).strip(), vorname=c["first_name"] or "",
                            nachname=c["last_name"], email=(c["email"] or "").lower(), telefon=c["phone"] or "", stadt=c["city"] or "",
                            position=c["position"] or "", arbeitgeber=c["employer"] or "", skills=c["skills"] or "", status=c["status"],
                            quelle=c["source"] or "", verfuegbar=c["available"] or ""))
        return out

    def auftraege(status="offen"):
        _need(u, "datenbank", "auftraege")
        sql = ("SELECT j.*, co.name AS company, ct.name AS contact, ct.email AS contact_email, "
               "(SELECT COUNT(*) FROM rc_pipeline p WHERE p.job_id=j.id) AS n FROM rc_jobs j "
               "LEFT JOIN rc_companies co ON co.id=j.company_id LEFT JOIN rc_contacts ct ON ct.id=j.contact_id")
        rows = db.q(sql + (" WHERE j.status=?" if status else "") + " ORDER BY j.id", (status,) if status else ())
        return [_rec(id=r["id"], titel=r["title"], kunde=r["company"] or "", kunde_id=r["company_id"], stadt=r["city"] or "",
                     status=r["status"], ansprechpartner=r["contact"] or "", ansprechpartner_email=(r["contact_email"] or "").lower(),
                     kandidaten=r["n"]) for r in rows]

    def kunden(status=None):
        _need(u, "datenbank", "kunden")
        rows = db.q("SELECT * FROM rc_companies" + (" WHERE status=?" if status else "") + " ORDER BY name", (status,) if status else ())
        out = []
        for r in rows:
            kontakte = [_rec(name=c["name"], email=(c["email"] or "").lower(), position=c["position"] or "")
                        for c in db.q("SELECT * FROM rc_contacts WHERE company_id=? ORDER BY name", (r["id"],))]
            out.append(_rec(id=r["id"], name=r["name"], stadt=r["city"] or "", branche=r["industry"] or "", status=r["status"],
                            kontakte=kontakte))
        return out

    def gesendet(tage=30, an=None, betreff=None):
        _need(u, "mail", "gesendet")
        tage = max(1, min(int(tage), 365))
        msgs = ctx.p.sent(ctx.mailbox, int(ctx.now - tage * D), int(ctx.now))
        out = []
        for m in sorted(msgs, key=lambda m: m.get("at") or 0, reverse=True)[:500]:
            if an and not any(_contains(e, an) or _contains(n, an) for n, e in m.get("to") or []):
                continue
            if betreff and not _contains(m.get("subject"), betreff):
                continue
            out.append(_mail_rec(m, ctx))
        return out

    def posteingang(kategorie=None, tage=14, ungelesen=None, suche=None):
        _need(u, "mail", "posteingang")
        sql = "SELECT * FROM mail_sort WHERE mailbox=? AND at>=?"
        args = [ctx.mailbox, int(ctx.now - max(1, min(int(tage), 365)) * D)]
        if kategorie:
            sql += " AND category=?"
            args.append(kategorie)
        out = []
        for r in db.q(sql + " ORDER BY at DESC LIMIT 500", args):
            read = bool(r.get("read_at"))
            if ungelesen is True and read or ungelesen is False and not read:
                continue
            if suche and not any(_contains(r[k], suche) for k in ("subject", "from_email", "from_name", "preview")):
                continue
            out.append(_rec(id=r["id"], von=(r["from_email"] or "").lower(), von_name=r["from_name"] or "", betreff=r["subject"] or "",
                            vorschau=(r["preview"] or "")[:300], kategorie=r["category"], datum=int(r["at"] or 0),
                            tage_her=int((ctx.now - (r["at"] or ctx.now)) // D), gelesen=read, verlauf=r["conversation_id"] or "",
                            message_id=r["message_id"]))
        return out

    def antwort_da(mail):
        sent_at = mail.get("datum") or 0
        return any(t["direction"] == "in" and not t.get("auto") and (t.get("at") or 0) > sent_at for t in _thread(ctx, mail))

    def verlauf(mail):
        from . import sorting
        return [_rec(richtung="rein" if t["direction"] == "in" else "raus", von=t.get("from_email") or "", betreff=t.get("subject") or "",
                     datum=int(t.get("at") or 0), text=sorting.readable(t.get("text") or "")[:1500]) for t in _thread(ctx, mail)]

    def termine(tage=7, person=None):
        _need(u, "kalender", "termine")
        who = None
        if person:
            p = db.one("SELECT id FROM users WHERE active=1 AND (lower(name) LIKE ? OR lower(email)=?)",
                       ("%" + str(person).lower() + "%", str(person).lower()))
            if not p:
                raise ScriptError("Person „%s“ gibt es nicht im Team." % person)
            who = p["id"]
        evs = calendar_.events(u, int(ctx.now), int(ctx.now + max(1, min(int(tage), 365)) * D), who) if u else []
        return [_rec(id=e["id"], titel=e["title"], beginn=e["start"], ende=e["end"], ort=e.get("location") or "", art=e["kind"],
                     teilnehmer=[p["name"] for p in e.get("people") or []]) for e in evs]

    def team():
        return [_rec(name=r["name"], email=r["email"], rolle=auth.ROLE_LABEL.get(r["role"], r["role"]))
                for r in db.q("SELECT name, email, role FROM users WHERE active=1 ORDER BY name")]

    def vorlagen():
        return [r["name"] for r in db.q("SELECT name FROM templates ORDER BY name")]

    def schon_geschrieben(an, tage=None, betreff=None):
        return any(_written(ctx, e, tage, betreff) for _, e in _recipients(an))

    def _queue(kind, an, betreff, text, vorlage, antwort_auf, erneut_nach_tagen, felder, anweisung=None):
        to = _recipients(an)
        if text is not None and not isinstance(text, str) or betreff is not None and not isinstance(betreff, str):
            raise ScriptError("betreff und text müssen Texte sein.")
        if felder is not None and not isinstance(felder, dict):
            raise ScriptError("felder: Wörterbuch wie {\"termin\": \"Do 10 Uhr\"} erwartet.")
        if antwort_auf is not None and not (isinstance(antwort_auf, dict) and antwort_auf.get("verlauf")):
            raise ScriptError("antwort_auf: Mail aus gesendet() oder posteingang() erwartet.")
        label = ", ".join(e for _, e in to)
        for _, e in to:
            why = _blocked(e)
            if why:
                ctx.skipped.append({"to": label, "subject": betreff or "", "reason": why})
                return False
        tpl = None
        if kind == "mail":
            if vorlage:
                tpl = db.one("SELECT * FROM templates WHERE name=? OR CAST(id AS TEXT)=?", (str(vorlage), str(vorlage)))
                if not tpl:
                    raise ScriptError("Vorlage „%s“ gibt es nicht. Vorhanden: %s." % (vorlage, ", ".join(vorlagen()[:20])))
            elif not (text or "").strip():
                raise ScriptError("mail(): text oder vorlage angeben.")
        ref_subject = (antwort_auf or {}).get("betreff") or ""
        subject = (betreff or "").strip() or ((("AW: " + ref_subject) if ref_subject and not ref_subject.lower().startswith(("aw:", "re:")) else ref_subject)
                                              if antwort_auf else "")
        if kind == "mail":
            try:
                mail = build(ctx, to, subject, text, tpl, felder, antwort_auf)
            except compose.TemplateError as e:
                raise ScriptError(str(e))
            subject = mail["subject"]
        else:
            if not subject:
                raise ScriptError("mail_claude(): betreff angeben (oder antwort_auf).")
            mail = {"subject": subject, "plain": "(Text schreibt Claude nach der Anweisung: %s)" % anweisung, "html": "", "fixes": [], "warnings": []}
        if not subject.strip():
            raise ScriptError("Betreff fehlt (betreff angeben oder eine Vorlage mit Betreff).")
        for _, e in to:
            if _written(ctx, e, erneut_nach_tagen, subject, exact=True):
                ctx.skipped.append({"to": label, "subject": subject, "reason": "schon geschrieben" + (
                    " (in den letzten %s Tagen)" % erneut_nach_tagen if erneut_nach_tagen else "")})
                return False
        if len(ctx.mails) >= ctx.room:
            ctx.skipped.append({"to": label, "subject": subject, "reason": "Höchstzahl pro Lauf oder Tageslimit erreicht"})
            return False
        ctx.mails.append({"kind": kind, "to": to, "subject": subject, "plain": mail["plain"], "html": mail["html"],
                          "fixes": mail["fixes"] + mail["warnings"], "anweisung": anweisung, "felder": felder or {},
                          "conv": (antwort_auf or {}).get("verlauf"), "message_id": (antwort_auf or {}).get("message_id") or (antwort_auf or {}).get("id"),
                          "ref": (antwort_auf or {}).get("datum")})
        return True

    def mail(an, betreff=None, text=None, vorlage=None, antwort_auf=None, erneut_nach_tagen=None, felder=None):
        _need(u, "mail.bearbeiten", "mail")
        return _queue("mail", an, betreff, text, vorlage, antwort_auf, erneut_nach_tagen, felder)

    def mail_claude(an, anweisung, betreff=None, antwort_auf=None, erneut_nach_tagen=None):
        _need(u, "mail.bearbeiten", "mail_claude")
        if not isinstance(anweisung, str) or len(anweisung.strip()) < 5:
            raise ScriptError("mail_claude(): anweisung für Claude fehlt.")
        return _queue("claude", an, betreff, None, None, antwort_auf, erneut_nach_tagen, None, anweisung.strip()[:3000])

    def melden(text):
        if len(ctx.report) < 300:
            ctx.report.append(_text(text)[:500])

    def notiz(kandidat, text):
        _need(u, "datenbank.bearbeiten", "notiz")
        cid = kandidat.get("kandidat_id") or kandidat.get("id") if isinstance(kandidat, dict) else kandidat
        if not isinstance(cid, int) or not db.one("SELECT id FROM rc_candidates WHERE id=?", (cid,)):
            raise ScriptError("notiz(): Kandidat nicht gefunden.")
        if not _text(text).strip():
            raise ScriptError("notiz(): Text fehlt.")
        if len(ctx.notes) < 200:
            ctx.notes.append((cid, _text(text).strip()[:2000]))

    out = {k: Native(v, k) for k, v in locals().items() if callable(v) and not k.startswith("_") and k not in ("u",)}
    out.update(builtins())
    return out


def builtins():
    def b_print(interp, *vals):
        if len(interp.output) < MAX_OUTPUT:
            interp.output.append(" ".join(_text(v) for v in vals)[:1000])

    def b_sorted(interp, seq, key=None, reverse=False):
        items = interp.iterate(seq)
        if key is None:
            return sorted(items, reverse=bool(reverse))
        keyed = [(interp.call(key, [x]), i, x) for i, x in enumerate(items)]
        return [x for _, _, x in sorted(keyed, key=lambda t: (t[0], t[1]), reverse=bool(reverse))]

    def b_minmax(fn):
        def f(interp, *args, key=None, default=None):
            items = interp.iterate(args[0]) if len(args) == 1 else list(args)
            if not items:
                return default
            if key is None:
                return fn(items)
            return fn(items, key=lambda x: interp.call(key, [x]))
        return f

    def b_range(*args):
        r = range(*[int(a) for a in args])
        if len(r) > MAX_LIST:
            raise ScriptError("range zu groß (höchstens %d)." % MAX_LIST)
        return list(r)

    def b_list(interp, v=()):
        return list(interp.iterate(v))

    def b_dict(*args, **kw):
        d = dict(*args, **kw)
        return d

    def b_enumerate(interp, v, start=0):
        return [(i + start, x) for i, x in enumerate(interp.iterate(v))]

    def b_zip(interp, *vs):
        return list(zip(*[interp.iterate(v) for v in vs]))

    def b_any(interp, v):
        return any(interp.iterate(v))

    def b_all(interp, v):
        return all(interp.iterate(v))

    def b_sum(interp, v, start=0):
        return sum(interp.iterate(v), start)

    def b_len(v):
        if not isinstance(v, (str, list, tuple, dict)):
            raise ScriptError("len() geht nur bei Texten und Listen, nicht bei %s." % _typename(v))
        return len(v)

    def b_str(v=""):
        return _text(v) if not isinstance(v, str) else v

    def b_int(v=0):
        return int(v)

    def b_float(v=0.0):
        return float(v)

    return {
        "print": Native(b_print, "print", True), "ausgabe": Native(b_print, "ausgabe", True),
        "sorted": Native(b_sorted, "sorted", True), "min": Native(b_minmax(min), "min", True), "max": Native(b_minmax(max), "max", True),
        "range": Native(b_range, "range"), "list": Native(b_list, "list", True), "dict": Native(b_dict, "dict"),
        "enumerate": Native(b_enumerate, "enumerate", True), "zip": Native(b_zip, "zip", True), "any": Native(b_any, "any", True),
        "all": Native(b_all, "all", True), "sum": Native(b_sum, "sum", True), "len": Native(b_len, "len"),
        "abs": Native(abs, "abs"), "round": Native(round, "round"), "str": Native(b_str, "str"), "int": Native(b_int, "int"),
        "float": Native(b_float, "float"), "bool": Native(bool, "bool")}


# ---------------------------------------------------------------- Mails setzen
def build(ctx, to, subject, text, tpl, felder, antwort_auf):
    """Mail nach DIN 5008 im Format des Absenders: aus Text (Hauptteil) oder Vorlage."""
    from . import engine
    s = ctx.settings
    ref = (antwort_auf or {}).get("datum") or ctx.now
    fields, contact = compose.fields_for(to, subject or "", ref, engine.sender_name(ctx.mailbox), ctx.now)
    fields.update({str(k): _text(v) for k, v in (felder or {}).items()})
    if tpl:
        t = dict(tpl)
        if subject:
            t["subject"] = subject.replace("{{", "{ {")
    else:
        t = {"subject": subject.replace("{{", "{ {"), "salutation": "", "body": text.replace("{{", "{ {"), "closing": ""}
    mail = compose.render(t, fields, contact, many=len(to) > 1, sender_name=fields.get("absender", ""), settings=s,
                          prefs=compose.prefs_for_mailbox(ctx.mailbox, s))
    return mail


# ---------------------------------------------------------------- Routine
def normalize(data):
    """Werkstatt-Routine prüfen: wann (wie bei plans, dazu Ereignis), Skript, Höchstzahl pro Lauf."""
    source = (data.get("skript") or "").replace("\r\n", "\n")
    parse(source)
    w = data.get("wann") or {"art": "zeitplan", "tage": ["Mo", "Di", "Mi", "Do", "Fr"], "uhrzeit": "09:00"}
    if (w.get("art") or "") == "ereignis":
        ev = w.get("ereignis") or "phase"
        if ev not in ("phase", "mail"):
            raise ScriptError("Ereignis: phase (neue Phase im Recruiting) oder mail (neue Mail im Posteingang).")
        phase = w.get("phase") or None
        if phase and phase not in recruit.STAGE_LABEL:
            raise ScriptError("Phase „%s“ gibt es nicht." % phase)
        when = {"art": "ereignis", "ereignis": ev, "phase": phase}
    else:
        try:
            when = plans.normalize({"wann": w, "wen": {"art": "adressen", "adressen": ["x@example.de"]}, "aktion": "bericht"})["wann"]
        except plans.PlanError as e:
            raise ScriptError(str(e))
    try:
        per_run = max(1, min(int(data.get("pro_lauf") or 20), 200))
    except (TypeError, ValueError):
        raise ScriptError("Höchstens pro Lauf muss eine Zahl sein.")
    return {"wann": when, "skript": source, "pro_lauf": per_run, "beschreibung": (data.get("beschreibung") or "").strip()[:1000]}


def when_text(w):
    if w.get("art") == "ereignis":
        if w.get("ereignis") == "mail":
            return "sofort bei neuer Mail im Posteingang"
        return "sofort, wenn ein Kandidat %s" % ("in die Phase „%s“ kommt" % recruit.STAGE_LABEL[w["phase"]] if w.get("phase") else "die Phase wechselt")
    return plans.when_text(w)


def first_run(params, now=None):
    if params["wann"]["art"] == "ereignis":
        return None
    return plans.first_run(params, now)


def next_after(params, after):
    if params["wann"]["art"] == "ereignis":
        return None
    return plans.next_after(params, after)


def describe(r):
    p = r.get("params") or {}
    text = (p.get("beschreibung") or "Skript aus der Werkstatt.").rstrip(".") + "."
    text += " Läuft %s, höchstens %d Mails je Lauf." % (when_text(p["wann"]), p.get("pro_lauf", 20))
    text += {"review": " Jede Mail wartet auf Freigabe.", "draft": " Mails landen als Entwurf im Postfach.",
             "auto": " Mails gehen ohne Freigabe raus."}.get(r.get("mode"), "")
    return text


def execute(routine, user, provider=None, now=None, dry=True, room=None, event=None, source=None):
    """Skript ausführen. dry: nur zeigen. Gibt (ctx, interp, fehler) zurück; bei Fehler passiert nichts."""
    now = now or time.time()
    p = routine["params"]
    ctx = Ctx(routine, user, provider, now, dry, room if room is not None else p.get("pro_lauf", 20), event)
    nat = natives(ctx)
    interp = Interp(nat)
    t0 = time.monotonic()
    err = None
    try:
        tree = parse(source if source is not None else p["skript"])
        g = Scope()
        g.vars["ereignis"] = Rec(event) if event else None
        try:
            interp.block(tree.body, g)
        except _Return:
            pass
        except (_Break, _Continue):
            raise ScriptError("break/continue nur in Schleifen.")
    except ScriptError as e:
        err = e
    ctx.ms = int((time.monotonic() - t0) * 1000)
    return ctx, interp, err


def preview(routine, user, provider=None, now=None, source=None, event=None):
    """Probelauf: was das Skript jetzt tun würde. Legt nichts an, verschickt nichts."""
    ctx, interp, err = execute(routine, user, provider, now, True, None, event, source)
    return {"ok": err is None, "fehler": str(err) if err else None, "zeile": err.line if err else None,
            "mails": [{"an": ", ".join(e for _, e in m["to"]), "betreff": m["subject"], "text": m["plain"][:4000],
                       "claude": m["kind"] == "claude", "antwort": bool(m["conv"])} for m in ctx.mails],
            "uebersprungen": ctx.skipped[:200], "bericht": ctx.report, "notizen": [{"kandidat": c, "text": t} for c, t in ctx.notes],
            "ausgabe": interp.output, "schritte": interp.steps, "ms": ctx.ms}


def preview_text(res):
    """Probelauf kurz für Claude (spart Nutzungslimit)."""
    if not res["ok"]:
        out = ["FEHLER %s" % res["fehler"]]
    else:
        out = ["OK: %d Mail(s), %d übersprungen, %d Bericht-Zeile(n), %d Notiz(en), %d Schritte, %d ms." % (
            len(res["mails"]), len(res["uebersprungen"]), len(res["bericht"]), len(res["notizen"]), res["schritte"], res["ms"])]
    for m in res["mails"][:15]:
        out.append("- Mail an %s | %s%s | %s" % (m["an"], m["betreff"], " (Claude schreibt)" if m["claude"] else "",
                                                 " ".join(m["text"].split())[:220]))
    if len(res["mails"]) > 15:
        out.append("- … und %d weitere" % (len(res["mails"]) - 15))
    out += ["- übersprungen: %s (%s)" % (s["to"], s["reason"]) for s in res["uebersprungen"][:10]]
    out += ["- Bericht: " + b for b in res["bericht"][:10]]
    out += ["- Notiz #%s: %s" % (n["kandidat"], n["text"][:120]) for n in res["notizen"][:5]]
    out += ["- ausgabe: " + o for o in res["ausgabe"][:20]]
    return "\n".join(out)


def run(routine, run_id, settings, provider, now, log, counts):
    """Echter Lauf (vom Zeitplan, per Hand oder durch ein Ereignis). Gibt True zurück, wenn die Routine danach fertig ist."""
    from . import engine
    owner = db.one("SELECT * FROM users WHERE id=?", (routine["created_by"],))
    if not owner or not owner["active"]:
        raise engine.RoutineError("Das Konto, das diese Routine angelegt hat, ist gesperrt oder gelöscht.")
    room = max(0, min(routine["daily_limit"] - engine.sent_today(routine["id"]),
                      int(settings["global_daily_limit"] or 50) - engine.sent_today(), routine["params"].get("pro_lauf", 20)))
    event = _events.pop(routine["id"], None)
    ctx, interp, err = execute(routine, owner, provider, now, False, room, event)
    for o in interp.output[:50]:
        log.append({"result": "ausgabe", "reason": o})
    if err:
        log.append({"result": "Fehler", "reason": str(err)})
        calendar_.notify(routine["created_by"], "routine", "Skript „%s“: Fehler" % routine["name"], str(err),
                         "#/mail/werkstatt/%d" % routine["id"])
        raise engine.RoutineError("Skript: %s" % err)
    for sk in ctx.skipped:
        log.append({"to": sk["to"], "subject": sk["subject"], "reason": sk["reason"], "result": "übersprungen"})
    counts["skipped"] += len(ctx.skipped)
    counts["found"] = len(ctx.mails)
    for m in ctx.mails:
        _commit_mail(routine, run_id, m, provider, log, counts)
    for cid, text in ctx.notes:
        recruit.add_note(owner, "kandidat", cid, "notiz", text)
    if ctx.notes:
        log.append({"result": "Notizen", "reason": "%d Notiz(en) bei Kandidaten" % len(ctx.notes)})
    if ctx.report:
        calendar_.notify(routine["created_by"], "routine", "Bericht „%s“" % routine["name"], "\n".join("- " + r for r in ctx.report[:100]),
                         "#/mail/werkstatt/%d" % routine["id"])
        log.append({"result": "Bericht", "reason": "%d Zeile(n) an %s" % (len(ctx.report), owner["name"])})
    return routine["params"]["wann"]["art"] == "einmalig"


def _commit_mail(routine, run_id, m, provider, log, counts):
    from . import engine
    label = ", ".join(e for _, e in m["to"])
    entry = {"to": label, "subject": m["subject"]}
    conv = m["conv"] or "ws-%d-%s" % (routine["id"], label)
    if m["kind"] == "claude":
        meta = {"du": None, "fields": m["felder"], "ref": m["ref"] or db.now(), "subject": m["subject"], "stufe": 1, "betreff_fest": True}
        db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, subject, plain, html, "
             "fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (run_id, routine["id"], routine["mailbox"], conv, m["message_id"], json.dumps(m["to"]), label, m["subject"],
              m["anweisung"], "", json.dumps(meta, ensure_ascii=False), "claude", db.now()))
        counts["queued"] += 1
        log.append(dict(entry, result="wartet auf Claude", reason="Skript"))
        return
    oid = db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, subject, plain, html, "
               "fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (run_id, routine["id"], routine["mailbox"], conv, m["message_id"], json.dumps(m["to"]), label, m["subject"],
                m["plain"], m["html"], json.dumps(m["fixes"], ensure_ascii=False), "pending", db.now()))
    if routine["mode"] == "auto" and routine["approved_by"]:
        res = engine.deliver(oid, None, action="send", provider=provider)
        ok = res["status"] == "sent"
        counts["sent"] += 1 if ok else 0
        log.append(dict(entry, result="gesendet" if ok else "Fehler", reason=res.get("error") or "Skript"))
    elif routine["mode"] == "draft":
        res = engine.deliver(oid, None, action="draft", provider=provider)
        ok = res["status"] == "draft"
        counts["queued"] += 1 if ok else 0
        log.append(dict(entry, result="Entwurf im Postfach" if ok else "Fehler", reason=res.get("error") or "Skript"))
    else:
        counts["queued"] += 1
        log.append(dict(entry, result="zur Freigabe", reason="Skript"))


# ---------------------------------------------------------------- Ereignisse
_events = {}


def fire(event, **info):
    """Aktive Werkstatt-Routinen mit Auslöser Ereignis sofort laufen lassen (aus plans.fire)."""
    from . import engine
    done = []
    for r in db.q("SELECT id, params, mailbox FROM routines WHERE status='active' AND kind='skript'"):
        try:
            w = json.loads(r["params"] or "{}").get("wann") or {}
            if w.get("art") != "ereignis" or w.get("ereignis") != event:
                continue
            if event == "phase" and w.get("phase") and info.get("stage") != w["phase"]:
                continue
            if event == "mail" and info.get("mailbox") and r["mailbox"] != info["mailbox"]:
                continue
            ev = {"art": event}
            if event == "phase":
                ev.update(phase=info.get("stage"), kandidat_id=info.get("candidate_id"), auftrag_id=info.get("job_id"))
            _events[r["id"]] = ev
            done.append(engine.run_routine(r["id"], "Ereignis"))
        except Exception as e:      # noqa: BLE001 – läuft im Hintergrund, Fehler kommen ins Protokoll
            _events.pop(r["id"], None)
            db.audit(None, "Skript-Routine fehlgeschlagen", "#%s: %s" % (r["id"], e))
    return done


# ---------------------------------------------------------------- Speichern, Versionen
def save(user, data, rid=None):
    """Skript-Routine anlegen oder ändern. Sie ist danach immer „nicht freigegeben“. Jede Fassung wird als Version gemerkt."""
    from . import engine
    if not auth.has(user, "mail.bearbeiten"):
        raise engine.RoutineError("Skripte bauen darf, wer Mail-Routinen bearbeiten darf.")
    try:
        params = normalize(data)
    except ScriptError as e:
        raise engine.RoutineError(str(e))
    if rid:
        old = engine.get_routine(rid)
        if not old or old["kind"] != "skript" or old["status"] == "deleted":
            raise engine.RoutineError("Skript nicht gefunden.")
        last = db.one("SELECT source, wann FROM ws_versions WHERE routine_id=? ORDER BY id DESC LIMIT 1", (rid,))
    r = engine.save_routine({"name": data.get("name"), "kind": "skript", "params": params, "mode": data.get("mode") or "review",
                             "daily_limit": data.get("daily_limit") or 50, "mailbox": data.get("mailbox")}, user, rid)
    wann = json.dumps(params["wann"], ensure_ascii=False)
    if not rid or not last or last["source"] != params["skript"] or last["wann"] != wann:
        db.x("INSERT INTO ws_versions(routine_id, source, wann, note, user_id, user_name, created) VALUES(?,?,?,?,?,?,?)",
             (r["id"], params["skript"], wann, (data.get("notiz") or "").strip()[:300], user["id"], user["name"], db.now()))
    return r


def versions(rid, limit=30):
    return db.q("SELECT id, note, user_name, created, length(source) AS size FROM ws_versions WHERE routine_id=? ORDER BY id DESC LIMIT ?",
                (rid, limit))


def version(rid, vid):
    v = db.one("SELECT * FROM ws_versions WHERE routine_id=? AND id=?", (rid, vid))
    if not v:
        raise LookupError("Version nicht gefunden.")
    v["wann"] = json.loads(v["wann"] or "{}")
    return v


def scripts(user):
    """Werkstatt-Routinen, die der Nutzer sieht (eigene; Admins alle)."""
    from . import engine
    rows = db.q("SELECT * FROM routines WHERE kind='skript' AND status!='deleted' ORDER BY updated DESC")
    out = []
    for r in map(engine.routine_row, rows):
        if auth.is_admin(user) or r["created_by"] == user["id"]:
            u = db.one("SELECT name FROM users WHERE id=?", (r["created_by"],))
            r["owner_name"] = u["name"] if u else ""
            out.append(r)
    return out


def get(user, rid):
    from . import engine
    r = engine.get_routine(rid)
    if not r or r["kind"] != "skript" or r["status"] == "deleted":
        raise LookupError("Skript nicht gefunden.")
    if not auth.is_admin(user) and r["created_by"] != user["id"]:
        raise PermissionError("Nur eigene Skripte (oder als Admin).")
    r["versions"] = versions(rid)
    return r
