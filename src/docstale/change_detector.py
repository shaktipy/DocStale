"""AST-based Python API change detector (Filter 1)."""

import ast
import logging
from dataclasses import dataclass

from docstale.models import ChangedFile, SymbolChange

logger = logging.getLogger(__name__)


@dataclass
class _ExtractedSymbol:
    symbol: str
    kind: str  # "function" | "class" | "constant"
    signature: str
    defaults: str
    decorators: list[str]
    docstring: str | None
    source: str
    param_names: list[str]


def _get_source_segment(source: str, node: ast.AST) -> str:
    segment = ast.get_source_segment(source, node)
    return segment if segment is not None else ast.unparse(node)


def _format_arg(arg: ast.arg) -> str:
    if arg.annotation is not None:
        return f"{arg.arg}: {ast.unparse(arg.annotation)}"
    return arg.arg


def _function_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []
    for pos in args.posonlyargs:
        parts.append(_format_arg(pos))
    if args.posonlyargs:
        parts.append("/")
    for arg in args.args:
        parts.append(_format_arg(arg))
    if args.vararg is not None:
        parts.append(f"*{_format_arg(args.vararg)}")
    elif args.kwonlyargs:
        parts.append("*")
    for kw in args.kwonlyargs:
        parts.append(_format_arg(kw))
    if args.kwarg is not None:
        parts.append(f"**{_format_arg(args.kwarg)}")
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return f"{prefix}{node.name}({', '.join(parts)}){ret}"


def _function_defaults(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    pos_defaults = [ast.unparse(d) for d in node.args.defaults]
    kw_defaults = [ast.unparse(d) if d is not None else "None" for d in node.args.kw_defaults]
    return f"pos={pos_defaults}|kw={kw_defaults}"


def _function_param_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    names: list[str] = []
    for arg in [
        *node.args.posonlyargs,
        *node.args.args,
        *node.args.kwonlyargs,
    ]:
        if arg.arg not in {"self", "cls"}:
            names.append(arg.arg)
    if node.args.vararg is not None:
        names.append(node.args.vararg.arg)
    if node.args.kwarg is not None:
        names.append(node.args.kwarg.arg)
    return names


def _extract_symbols(source: str) -> dict[str, _ExtractedSymbol]:
    tree = ast.parse(source)
    symbols: dict[str, _ExtractedSymbol] = {}

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols[node.name] = _ExtractedSymbol(
                symbol=node.name,
                kind="function",
                signature=_function_signature(node),
                defaults=_function_defaults(node),
                decorators=[ast.unparse(d) for d in node.decorator_list],
                docstring=ast.get_docstring(node),
                source=_get_source_segment(source, node),
                param_names=_function_param_names(node),
            )
        elif isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            keywords = [f"{k.arg}={ast.unparse(k.value)}" for k in node.keywords]
            symbols[node.name] = _ExtractedSymbol(
                symbol=node.name,
                kind="class",
                signature=f"class {node.name}({', '.join([*bases, *keywords])})",
                defaults="",
                decorators=[ast.unparse(d) for d in node.decorator_list],
                docstring=ast.get_docstring(node),
                source=_get_source_segment(source, node),
                param_names=[],
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qual = f"{node.name}.{item.name}"
                    symbols[qual] = _ExtractedSymbol(
                        symbol=qual,
                        kind="function",
                        signature=_function_signature(item),
                        defaults=_function_defaults(item),
                        decorators=[ast.unparse(d) for d in item.decorator_list],
                        docstring=ast.get_docstring(item),
                        source=_get_source_segment(source, item),
                        param_names=_function_param_names(item),
                    )
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                symbols[target.id] = _ExtractedSymbol(
                    symbol=target.id,
                    kind="constant",
                    signature=target.id,
                    defaults=ast.unparse(node.value),
                    decorators=[],
                    docstring=None,
                    source=_get_source_segment(source, node),
                    param_names=[],
                )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            val = ast.unparse(node.value) if node.value is not None else ""
            symbols[node.target.id] = _ExtractedSymbol(
                symbol=node.target.id,
                kind="constant",
                signature=f"{node.target.id}: {ast.unparse(node.annotation)}",
                defaults=val,
                decorators=[],
                docstring=None,
                source=_get_source_segment(source, node),
                param_names=[],
            )

    return symbols


def _diff_symbol(
    file_path: str, old: _ExtractedSymbol, new: _ExtractedSymbol
) -> SymbolChange | None:
    if old.decorators != new.decorators:
        change_type = "decorator"
    elif old.defaults != new.defaults:
        change_type = "default"
    elif old.signature != new.signature:
        change_type = "signature"
    elif old.docstring != new.docstring:
        change_type = "docstring"
    else:
        return None

    combined_params = list(dict.fromkeys([*old.param_names, *new.param_names]))
    return SymbolChange(
        file=file_path,
        symbol=new.symbol,
        kind=new.kind,  # type: ignore[arg-type]
        change_type=change_type,  # type: ignore[arg-type]
        old_source=old.source,
        new_source=new.source,
        param_names=combined_params,
    )


def detect_changes(files: list[ChangedFile]) -> list[SymbolChange]:
    """Compare ASTs of base and head Python files and emit meaningful SymbolChange records."""
    changes: list[SymbolChange] = []

    for changed_file in files:
        try:
            base_symbols = (
                _extract_symbols(changed_file.base_source)
                if changed_file.base_source is not None
                else {}
            )
            head_symbols = (
                _extract_symbols(changed_file.head_source)
                if changed_file.head_source is not None
                else {}
            )
        except SyntaxError as exc:
            logger.warning("Skipping %s due to syntax error: %s", changed_file.path, exc)
            continue

        all_names = list(dict.fromkeys([*base_symbols.keys(), *head_symbols.keys()]))
        for name in all_names:
            old = base_symbols.get(name)
            new = head_symbols.get(name)
            if old is None and new is not None:
                changes.append(
                    SymbolChange(
                        file=changed_file.path,
                        symbol=new.symbol,
                        kind=new.kind,  # type: ignore[arg-type]
                        change_type="added",
                        old_source=None,
                        new_source=new.source,
                        param_names=new.param_names,
                    )
                )
            elif old is not None and new is None:
                changes.append(
                    SymbolChange(
                        file=changed_file.path,
                        symbol=old.symbol,
                        kind=old.kind,  # type: ignore[arg-type]
                        change_type="removed",
                        old_source=old.source,
                        new_source=None,
                        param_names=old.param_names,
                    )
                )
            elif old is not None and new is not None:
                diff = _diff_symbol(changed_file.path, old, new)
                if diff is not None:
                    changes.append(diff)

    return changes
