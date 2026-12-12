"""Conservative stage-A Python admission and region boundaries (not a sandbox)."""

import ast
import copy
import math
from dataclasses import dataclass


class ScriptValidationError(ValueError):
    """Expected Plan admission failure, shared by managed and native validation."""


BUILTINS = (
    "abs",
    "all",
    "any",
    "bool",
    "dict",
    "enumerate",
    "float",
    "int",
    "len",
    "list",
    "max",
    "min",
    "range",
    "reversed",
    "round",
    "sorted",
    "str",
    "sum",
    "zip",
)
METHODS = (
    "append",
    "count",
    "endswith",
    "get",
    "items",
    "join",
    "keys",
    "lower",
    "replace",
    "reverse",
    "sort",
    "split",
    "startswith",
    "strip",
    "upper",
    "values",
)
MUTATING = frozenset(("append", "reverse", "sort"))
MUTATION_EXPRESSION_ERROR = "mutating methods must be standalone region statements, not assignment values, conditions, arguments or return expressions"
PRIMITIVES = frozenset(("call", "goal", "plan"))
LEGACY_HELPERS = frozenset(("append", "json_encode", "concat_text", "replace_text"))
ALLOWED = {
    ast.Module,
    ast.Assign,
    ast.AugAssign,
    ast.Expr,
    ast.For,
    ast.If,
    ast.Pass,
    ast.Constant,
    ast.Name,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.Subscript,
    ast.Slice,
    ast.BoolOp,
    ast.UnaryOp,
    ast.Compare,
    ast.BinOp,
    ast.Call,
    ast.Attribute,
    ast.Load,
    ast.Store,
    ast.keyword,
    ast.And,
    ast.Or,
    ast.Not,
    ast.USub,
    ast.UAdd,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Mod,
    ast.FloorDiv,
    ast.Pow,
    ast.ListComp,
    ast.DictComp,
    ast.comprehension,
    ast.IfExp,
    ast.JoinedStr,
    ast.FormattedValue,
    ast.Lambda,
    ast.arguments,
    ast.arg,
}


def validate_python(source):
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError) as exc:
        raise ScriptValidationError(
            f"native syntax or nesting rejected: {exc}"
        ) from exc
    if len(list(ast.walk(tree))) > 500:
        raise ScriptValidationError("native AST exceeds 500 nodes")
    parents = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    for node in ast.walk(tree):
        if type(node) not in ALLOWED:
            raise ScriptValidationError(
                f'line {getattr(node, "lineno", 0)}: unsupported native syntax {type(node).__name__}'
            )
        if isinstance(node, ast.Name) and (
            node.id.startswith("_") or node.id in PRIMITIVES | LEGACY_HELPERS
        ):
            raise ScriptValidationError(
                f"native name is reserved or managed: {node.id}"
            )
        if isinstance(node, ast.Assign) and (
            len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name)
        ):
            raise ScriptValidationError("native assignment requires one local name")
        if isinstance(node, ast.AugAssign) and not isinstance(node.target, ast.Name):
            raise ScriptValidationError(
                "native augmented assignment requires a local name"
            )
        if isinstance(node, ast.For) and (
            not isinstance(node.target, ast.Name) or node.orelse
        ):
            raise ScriptValidationError("native for requires a name and no else clause")
        if isinstance(node, ast.comprehension) and (
            not isinstance(node.target, ast.Name) or node.is_async
        ):
            raise ScriptValidationError(
                "native comprehension requires a synchronous local name"
            )
        if isinstance(node, ast.Attribute):
            parent = parents.get(node)
            if (
                node.attr not in METHODS
                or not isinstance(parent, ast.Call)
                or parent.func is not node
            ):
                raise ScriptValidationError(
                    "native attributes are restricted to approved method calls; use subscripts for data"
                )
            if node.attr in MUTATING and not isinstance(node.value, ast.Name):
                raise ScriptValidationError(
                    "mutating native methods require a named local receiver"
                )
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr in MUTATING:
                parent = parents.get(node)
                if not isinstance(parent, ast.Expr) or parent.value is not node:
                    raise ScriptValidationError(MUTATION_EXPRESSION_ERROR)
                expected = 1 if node.func.attr == "append" else 0
                allowed_keywords = (
                    {"key", "reverse"} if node.func.attr == "sort" else set()
                )
                if len(node.args) != expected or any(
                    k.arg not in allowed_keywords for k in node.keywords
                ):
                    raise ScriptValidationError(
                        f"invalid {node.func.attr} argument structure"
                    )
            if not (
                isinstance(node.func, ast.Name)
                and node.func.id in BUILTINS
                or isinstance(node.func, ast.Attribute)
                and node.func.attr in METHODS
            ):
                raise ScriptValidationError("indirect or unapproved native invocation")
            if any(k.arg is None for k in node.keywords):
                raise ScriptValidationError("native keyword unpacking is unsupported")
        if isinstance(node, ast.Lambda):
            parent = parents.get(node)
            if not isinstance(parent, ast.keyword) or parent.arg != "key":
                raise ScriptValidationError(
                    "lambdas are supported only as sorting keys"
                )
            if (
                node.args.defaults
                or node.args.kw_defaults
                or node.args.vararg
                or node.args.kwarg
            ):
                raise ScriptValidationError(
                    "sorting lambda must have plain local arguments"
                )
        if isinstance(node, ast.Name) and node.id in BUILTINS:
            parent = parents.get(node)
            if (
                not isinstance(parent, ast.Call)
                or parent.func is not node
                or not isinstance(node.ctx, ast.Load)
            ):
                raise ScriptValidationError(
                    "native builtin names cannot be stored or aliased"
                )
    if len(list(ast.walk(_normalize_python(tree)))) > 500:
        raise ScriptValidationError("normalized native AST exceeds 500 nodes")
    return tree


def copy_list(value):
    """Internal normalization primitive; never a model-visible builtin."""
    if type(value) is not list:
        raise TypeError("native mutating methods require a list receiver")
    return list(value)


def _normalize_python(tree):
    """Value-producing replacements; no alias graph or persistent identity."""

    class ValueAssignments(ast.NodeTransformer):
        def visit_AugAssign(self, node):
            return ast.copy_location(
                ast.Assign(
                    [node.target],
                    ast.BinOp(
                        ast.Name(node.target.id, ast.Load()), node.op, node.value
                    ),
                ),
                node,
            )

        def visit_Expr(self, node):
            call = node.value
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr in MUTATING
            ):
                return self.generic_visit(node)
            name, method = call.func.value.id, call.func.attr
            detached = ast.Call(
                ast.Name("_tulga_list", ast.Load()), [ast.Name(name, ast.Load())], []
            )
            if method == "append":
                replacement = ast.BinOp(
                    detached, ast.Add(), ast.List(call.args, ast.Load())
                )
            elif method == "reverse":
                replacement = ast.Call(
                    ast.Name("list", ast.Load()),
                    [ast.Call(ast.Name("reversed", ast.Load()), [detached], [])],
                    [],
                )
            else:
                replacement = ast.Call(
                    ast.Name("sorted", ast.Load()), [detached], call.keywords
                )
            return ast.copy_location(
                ast.Assign([ast.Name(name, ast.Store())], replacement), node
            )

    return ast.fix_missing_locations(ValueAssignments().visit(copy.deepcopy(tree)))


def prepare_python(source):
    return _normalize_python(validate_python(source))


class Dependencies(ast.NodeVisitor):
    """Free reads and definitely assigned top-level outputs, with local scopes."""

    def __init__(self):
        self.inputs, self.outputs, self.defined, self.locals = (
            set(),
            set(),
            set(),
            set(),
        )

    def visit_Name(self, node):
        if isinstance(
            node.ctx, ast.Load
        ) and node.id not in self.defined | self.locals | set(BUILTINS):
            self.inputs.add(node.id)

    def visit_Assign(self, node):
        self.visit(node.value)
        name = node.targets[0].id
        self.outputs.add(name)
        self.defined.add(name)

    def visit_AugAssign(self, node):
        self.visit(ast.Name(node.target.id, ast.Load()))
        self.visit(node.value)
        self.outputs.add(node.target.id)
        self.defined.add(node.target.id)

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in MUTATING:
            self.outputs.add(node.func.value.id)

    def visit_Lambda(self, node):
        previous = self.locals.copy()
        self.locals.update(
            a.arg
            for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        )
        self.visit(node.body)
        self.locals = previous

    def _comprehension(self, node):
        previous = self.locals.copy()
        for generator in node.generators:
            self.visit(generator.iter)
            self.locals.add(generator.target.id)
            for condition in generator.ifs:
                self.visit(condition)
        for name in ("elt", "key", "value"):
            if hasattr(node, name):
                self.visit(getattr(node, name))
        self.locals = previous

    visit_ListComp = _comprehension
    visit_DictComp = _comprehension

    def visit_For(self, node):
        # Loop outputs are only reliable if initialized before the loop. Loop
        # variables are transient; auto-partitioning keeps loops managed.
        self.visit(node.iter)
        before = self.defined.copy()
        previous = self.locals.copy()
        self.locals.add(node.target.id)
        for statement in node.body:
            self.visit(statement)
        if self.outputs - before:
            raise ScriptValidationError(
                "native loop outputs must be initialized before the loop"
            )
        self.locals = previous
        self.defined = before

    def visit_If(self, node):
        raise ScriptValidationError(
            "native statement branches require managed control flow in stage A"
        )


def dependencies(tree):
    visitor = Dependencies()
    visitor.visit(tree)
    return tuple(sorted(visitor.inputs)), tuple(sorted(visitor.outputs))


@dataclass(frozen=True)
class Region:
    source: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    length: int


def region_at(statements, position):
    selected = []
    for text in statements[position:]:
        node = ast.parse(text).body[0]
        # Identity-preserving simple selections continue through managed access.
        if isinstance(node, ast.Assign) and isinstance(
            node.value, (ast.Name, ast.Subscript, ast.Attribute)
        ):
            break
        if not isinstance(node, (ast.Assign, ast.AugAssign, ast.Expr)):
            break
        try:
            # A sequence of individually valid statements may exceed the
            # worker budget. Stop before that boundary, not after preparation.
            validate_python("\n".join([*selected, text]))
        except ScriptValidationError:
            break
        selected.append(text)
    if not selected:
        return None
    source = "\n".join(selected)
    inputs, outputs = dependencies(ast.parse(source))
    return Region(source, inputs, outputs, len(selected)) if outputs else None


def needs_native(node):
    return any(
        isinstance(n, (ast.ListComp, ast.DictComp, ast.JoinedStr, ast.IfExp, ast.Slice))
        or isinstance(n, ast.Call)
        and (
            isinstance(n.func, ast.Attribute)
            or isinstance(n.func, ast.Name)
            and n.func.id in BUILTINS
        )
        or isinstance(n, ast.BinOp)
        and isinstance(n.op, (ast.Pow, ast.FloorDiv))
        for n in ast.walk(node)
    )


def validate_hybrid(tree, managed_validate):
    """Reuse managed admission after substituting validated computational pieces."""
    import copy

    class Admission(ast.NodeTransformer):
        def visit_Assign(self, node):
            try:
                validate_python(ast.unparse(node))
            except ScriptValidationError:
                return self.generic_visit(node)
            return ast.copy_location(ast.Assign(node.targets, ast.Constant(0)), node)

        def visit(self, node):
            if isinstance(node, ast.expr) and needs_native(node):
                # A managed invocation may contain a native argument, but its
                # placement/contract is still checked by managed admission.
                managed = [
                    n
                    for n in ast.walk(node)
                    if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Name)
                    and n.func.id in PRIMITIVES | LEGACY_HELPERS
                ]
                if not managed:
                    validate_python(ast.unparse(node))
                    if any(
                        isinstance(n, ast.Call)
                        and isinstance(n.func, ast.Attribute)
                        and n.func.attr in MUTATING
                        for n in ast.walk(node)
                    ):
                        raise ScriptValidationError(MUTATION_EXPRESSION_ERROR)
                    return ast.copy_location(ast.Constant(0), node)
            return super().visit(node)

        def visit_AugAssign(self, node):
            validate_python(ast.unparse(node))
            return ast.copy_location(ast.Assign([node.target], ast.Constant(0)), node)

        def visit_Expr(self, node):
            if isinstance(node.value, ast.Call) and isinstance(
                node.value.func, ast.Attribute
            ):
                validate_python(ast.unparse(node))
                return ast.copy_location(ast.Pass(), node)
            return self.generic_visit(node)

    for node in ast.walk(tree):
        # For/return are managed boundaries, even when their expressions are
        # native. Reject known non-JSON results before any preceding Calls run.
        # Do not reject iterators consumed within a native expression or region.
        expression = (
            node.iter
            if isinstance(node, ast.For)
            else node.value if isinstance(node, ast.Return) else None
        )
        if isinstance(expression, ast.Call):
            function = expression.func
            iterator = (
                function.id
                if isinstance(function, ast.Name)
                and function.id in {"range", "enumerate", "zip", "reversed"}
                else (
                    function.attr
                    if isinstance(function, ast.Attribute)
                    and function.attr in {"keys", "items", "values"}
                    else None
                )
            )
            if iterator:
                boundary = (
                    "for iterable" if isinstance(node, ast.For) else "return value"
                )
                raise ScriptValidationError(
                    f"line {node.lineno}: {boundary}: {iterator}() produces a non-JSON iterator/view "
                    "at a managed boundary; materialize a bounded JSON list before transfer "
                    "(convert tuple elements to lists too)"
                    + ("; use list(range(...))" if iterator == "range" else "")
                )
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Store)
            and node.id in set(BUILTINS) | PRIMITIVES | LEGACY_HELPERS
        ):
            raise ScriptValidationError(
                f"hybrid binding shadows a reserved function name: {node.id}"
            )
        if isinstance(node, ast.Name) and node.id in PRIMITIVES:
            parents = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
            parent = parents.get(node)
            if not isinstance(parent, ast.Call) or parent.func is not node:
                raise ScriptValidationError(
                    f"managed primitive cannot be aliased: {node.id}"
                )
    managed_validate(ast.fix_missing_locations(Admission().visit(copy.deepcopy(tree))))


def json_value(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is list:
        for item in value:
            json_value(item)
        return
    if type(value) is dict and all(type(k) is str for k in value):
        for item in value.values():
            json_value(item)
        return
    raise ValueError(
        f"native transfer requires finite JSON values, got {type(value).__name__}"
    )
