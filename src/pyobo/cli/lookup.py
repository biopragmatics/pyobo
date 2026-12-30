"""CLI for PyOBO lookups."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, ParamSpec, TypeVar

import click
from more_click import verbose_option
from typing_extensions import Unpack

from .utils import (
    echo_df,
    force_option,
    force_process_option,
    prefix_argument,
    strict_option,
    version_option,
)
from ..constants import GetOntologyKwargs, Prefix

if TYPE_CHECKING:
    import curies

__all__ = [
    "lookup",
]

P = ParamSpec("P")
T = TypeVar("T")


@click.group()
def lookup() -> None:
    """Lookup resources."""


def lookup_annotate(f: Callable[P, T]) -> Callable[P, T]:
    """Add appropriate decorators to lookup CLI functions."""
    signature = inspect.signature(f)
    param = signature.parameters["kwargs"]
    if param.kind is not inspect.Parameter.VAR_KEYWORD:
        raise ValueError("programmer error")
    for decorator in [
        lookup.command(),
        verbose_option,
        force_option,
        force_process_option,
        strict_option,
        version_option,
        click.option(
            "--progress/--no-progress",
            is_flag=True,
            default=True,
            help="Toggle progress bar",
            show_default=True,
        ),
    ]:
        f = decorator(f)  # type:ignore[operator]

    if param.annotation is None or param.annotation in {
        "Unpack[GetOntologyKwargs]",
        Unpack[GetOntologyKwargs],
    }:
        pass
    else:
        raise ValueError(f"unknown parameter type for {f}: {param.annotation}")
    return f


identifier_option = click.option("-i", "--identifier")


@lookup_annotate
@prefix_argument
@click.option("-t", "--target")
def xrefs(prefix: Prefix, target: str, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through xrefs for the given namespace to the second given namespace."""
    import bioregistry

    from ..api import get_filtered_xrefs, get_xrefs_df

    if target:
        target_norm = bioregistry.normalize_prefix(target)
        filtered_xrefs = get_filtered_xrefs(xref_prefix=target_norm, **kwargs)
        click.echo_via_pager(
            "\n".join(f"{identifier}\t{_xref}" for identifier, _xref in filtered_xrefs.items())
        )
    else:
        all_xrefs_df = get_xrefs_df(prefix, **kwargs)
        echo_df(all_xrefs_df)


@lookup_annotate
@prefix_argument
@click.option("-t", "--target", help="A prefix for filtering the object of mappings")
def mappings(target: str | None, prefix: Prefix, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through mappings for the given namespace."""
    import bioregistry
    from curies.dataframe import filter_df_by_prefixes

    from ..api import get_mappings_df

    mappings_df = get_mappings_df(prefix, **kwargs)
    if target:
        target = bioregistry.normalize_prefix(target, strict=True)
        mappings_df = filter_df_by_prefixes(mappings_df, column="object_id", prefixes=target)
    echo_df(mappings_df)


@lookup_annotate
@prefix_argument
@click.option(
    "--output",
    "-o",
    type=Path,
    help="Path to output SSSOM TSV file. If not given, defaults to STDOUT.",
)
@click.option("--chunksize", type=int)
def sssom(
    prefix: Prefix, output: str, chunksize: int | None, **kwargs: Unpack[GetOntologyKwargs]
) -> None:
    """Get SSSOM for the given resource."""
    import sys

    import sssom_pydantic

    from ..api.xrefs import _get_sssom_getter

    mapping_pack = _get_sssom_getter(prefix, chunksize=chunksize, **kwargs)()

    sssom_pydantic.write(
        mapping_pack.mappings,
        path=output or sys.stdout,
        converter=mapping_pack.converter,
        metadata=mapping_pack.mapping_set,
        exclude_columns={"predicate_label"},
    )


@lookup_annotate
@prefix_argument
def metadata(prefix: Prefix, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Print the metadata for the given namespace."""
    from ..api import get_metadata

    metadata = get_metadata(prefix, **kwargs)
    click.echo(metadata.model_dump_json(indent=2))


@lookup_annotate
@prefix_argument
def ids(prefix: Prefix, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the identifiers of entities in the given namespace."""
    from ..api import get_ids

    id_list = get_ids(prefix, **kwargs)
    if not id_list:
        click.secho("no data", fg="red")
    else:
        click.echo_via_pager("\n".join(id_list))


@lookup_annotate
@prefix_argument
@identifier_option
def names(prefix: Prefix, identifier: str | None, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the identifiers and names of entities in the given namespace."""
    from ..api import get_id_name_mapping

    id_to_name = get_id_name_mapping(prefix, **kwargs)
    _help_page_mapping(id_to_name, identifier=identifier)


@lookup_annotate
@identifier_option
def species(prefix: Prefix, identifier: str | None, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the identifiers and species of entities in the given namespace."""
    from ..api import get_id_species_mapping

    id_to_species = get_id_species_mapping(prefix, **kwargs)
    _help_page_mapping(id_to_species, identifier=identifier)


@lookup_annotate
@prefix_argument
@identifier_option
def definitions(prefix: str, identifier: str | None, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the identifiers and definitions of entities in the given namespace."""
    from ..api import get_id_definition_mapping

    id_to_definition = get_id_definition_mapping(prefix, **kwargs)
    _help_page_mapping(id_to_definition, identifier=identifier)


@lookup_annotate
@prefix_argument
def typedefs(prefix: Prefix, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the identifiers and names of typedefs in the given namespace."""
    from ..api import get_typedef_df

    df = get_typedef_df(**kwargs)
    echo_df(df)


def _help_page_mapping(
    id_to_name: Mapping[str, str | list[str]], *, identifier: str | None = None
) -> None:
    if not id_to_name:
        click.secho("no data", fg="red")
    elif identifier:
        value = id_to_name.get(identifier)
        if isinstance(value, str):
            click.echo(value)
        elif isinstance(value, list):
            click.echo("\n".join(value))
        else:
            click.secho(f"no data for {identifier}", fg="red")
    else:
        click.echo_via_pager(
            "\n".join(
                f"{key}\t{value}"
                for key, values in id_to_name.items()
                for value in ([values] if isinstance(values, str) else values)
            )
        )


@lookup_annotate
@prefix_argument
@identifier_option
def synonyms(prefix: Prefix, identifier: str | None, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through the synonyms for entities in the given namespace."""
    from ..api import get_id_synonyms_mapping

    id_to_synonyms = get_id_synonyms_mapping(prefix, **kwargs)
    if identifier is None:
        click.echo_via_pager(
            "\n".join(
                f"{identifier}\t{_synonym}"
                for identifier, _synonyms in id_to_synonyms.items()
                for _synonym in _synonyms
            )
        )
    else:
        synonyms = id_to_synonyms.get(identifier, [])
        if not synonyms:
            click.secho(f"No synonyms available for {identifier}", fg="red")
        else:
            click.echo_via_pager("\n".join(synonyms))


@lookup_annotate
@prefix_argument
@click.option(
    "--relation", help="CURIE for the relationship or just the ID if local to the ontology"
)
@click.option("--summarize", is_flag=True)
def relations(
    prefix: Prefix,
    relation: str,
    target: str | None,
    summarize: bool,
    **kwargs: Unpack[GetOntologyKwargs],
) -> None:
    """Page through the relations for entities in the given namespace."""
    from ..api import get_filtered_relations_df, get_relations_df

    if relation is None:
        relations_df = get_relations_df(prefix, **kwargs)
    else:
        relations_df = get_filtered_relations_df(prefix, relation, **kwargs)
    if summarize:
        click.echo(relations_df[relations_df.columns[2]].value_counts())
    else:
        echo_df(relations_df)


@lookup_annotate
@prefix_argument
@click.option("--include-part-of", is_flag=True)
@click.option("--include-has-member", is_flag=True)
def hierarchy(
    prefix: Prefix,
    include_part_of: bool,
    include_has_member: bool,
    **kwargs: Unpack[GetOntologyKwargs],
) -> None:
    """Page through the hierarchy for entities in the namespace."""
    from ..api import get_hierarchy

    h = get_hierarchy(
        prefix,
        include_part_of=include_part_of,
        include_has_member=include_has_member,
        **kwargs,
    )
    if h.number_of_edges() == 0:
        click.secho("no data", fg="red")
    else:
        click.echo_via_pager("\n".join(f"{u.curie}\t{v.curie}" for u, v in h.edges()))


@lookup_annotate
@click.argument("curie")
def ancestors(curie: str, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Look up ancestors."""
    from ..api import get_ancestors

    ancestors = get_ancestors(curie, **kwargs)
    _list_curies(ancestors, **kwargs)


@lookup_annotate
@click.argument("curie")
def descendants(curie: str, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Look up descendants."""
    from ..api import get_descendants

    descendants = get_descendants(curie, **kwargs)
    _list_curies(descendants, **kwargs)


def _list_curies(
    references: Iterable[curies.Reference] | None, **kwargs: Unpack[GetOntologyKwargs]
) -> None:
    if not references:
        return

    from ..api import get_name

    for reference in sorted(references or []):
        click.echo(f"{reference.curie}\t{get_name(reference, version=kwargs['version'])}")


@lookup_annotate
@prefix_argument
@click.option("-k", "--key", help="The CURIE for the predicate to filter to")
def properties(
    prefix: Prefix,
    key: str | None,
    **kwargs: Unpack[GetOntologyKwargs],
) -> None:
    """Page through the properties for entities in the given namespace."""
    from ..api import get_filtered_properties_df, get_properties_df

    if key is None:
        properties_df = get_properties_df(prefix, **kwargs)
    else:
        properties_df = get_filtered_properties_df(prefix, key, **kwargs)
    echo_df(properties_df)


@lookup_annotate
@prefix_argument
@identifier_option
def alts(
    prefix: Prefix,
    identifier: str | None,
    **kwargs: Unpack[GetOntologyKwargs],
) -> None:
    """Page through alt ids in a namespace."""
    from ..api import get_id_to_alts

    id_to_alts = get_id_to_alts(prefix, **kwargs)
    _help_page_mapping(id_to_alts, identifier=identifier)


@lookup_annotate
@prefix_argument
def prefixes(prefix: Prefix, **kwargs: Unpack[GetOntologyKwargs]) -> None:
    """Page through prefixes appearing in an ontology."""
    from ..getters import get_ontology

    ontology = get_ontology(prefix, **kwargs)
    for prefix_ in sorted(ontology._get_prefixes(), key=str.casefold):
        click.echo(prefix_)
