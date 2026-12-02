"""Compose the offline MS4.1 design without registering runtime operations."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1] / 'docs/design/ms41-v03-openapi'
METHODS = {'get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace'}


def _load(name: str) -> dict:
    return json.loads((DESIGN / name).read_text(encoding='utf-8'))


def _operations(spec: dict):
    for path, methods in spec.get('paths', {}).items():
        for method, operation in methods.items():
            if method in METHODS:
                yield path, method, operation


def _check_references(spec: dict) -> None:
    def walk(value):
        if isinstance(value, dict):
            if '$ref' in value:
                pointer = value['$ref']
                if not pointer.startswith('#/'):
                    raise ValueError(f'Only internal references are supported: {pointer}')
                target = spec
                try:
                    for part in pointer[2:].split('/'):
                        token = part.replace('~1', '/').replace('~0', '~')
                        if isinstance(target, list):
                            index = int(token)
                            if index < 0 or str(index) != token:
                                raise ValueError('Invalid array index')
                            target = target[index]
                        else:
                            target = target[token]
                except (KeyError, IndexError, TypeError, ValueError) as exc:
                    raise ValueError(f'Unresolved reference: {pointer}') from exc
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(spec)


def _add_boundary_examples(media: dict, scenarios: dict) -> None:
    model = media['schema']['$ref'].rsplit('/', 1)[1]
    for name, scenario in scenarios.items():
        if scenario['model'] == model:
            media['examples'][name] = {
                'summary': name.replace('_', ' '),
                'description': scenario['description'], 'value': scenario['value'],
                'x-example-kind': scenario['example_kind'], 'x-source-refs': scenario['source_refs']}


def compose(runtime: dict) -> dict:
    """Append fixed design sources; never overwrite a runtime path or component."""
    fragment = _load('overlay.json')
    catalogue = _load('catalogue.json')
    sources = _load('source-index.json')
    examples = _load('examples.json')
    design = copy.deepcopy(runtime)
    overlap = set(design['paths']) & set(fragment['paths'])
    if overlap:
        raise ValueError(f'Design path collision: {sorted(overlap)}')
    if set(fragment['components']) != {'schemas'}:
        raise ValueError('The methodology fragment may only add component schemas')
    schemas = design.setdefault('components', {}).setdefault('schemas', {})
    overlap = set(schemas) & set(fragment['components']['schemas'])
    if overlap:
        raise ValueError(f'Design component collision: {sorted(overlap)}')
    for _, _, operation in _operations(design):
        operation['x-implementation-status'] = 'implemented'
    design['paths'].update(fragment['paths'])
    schemas.update(fragment['components']['schemas'])
    identifiers = set()
    for _, _, operation in _operations(design):
        identifier = operation['operationId']
        if identifier in identifiers:
            raise ValueError(f'Design operationId collision: {identifier}')
        identifiers.add(identifier)
    for path, method, operation in _operations(fragment):
        if not path.startswith('/v3/methodology/') or operation.get('x-implementation-status') != 'planned':
            raise ValueError(f'Invalid planned operation: {method} {path}')
        entry = examples['operations'][method.upper() + ' ' + path]
        target = design['paths'][path][method]
        if 'requestBody' in target:
            target['requestBody']['content']['application/json']['examples'] = {'constructed': entry['request']}
        for status, response in target['responses'].items():
            if not status.startswith('2') or 'application/json' not in response.get('content', {}):
                continue
            media = response['content']['application/json']
            media['examples'] = {'constructed': entry['responses'][status]}
            if method == 'post' or path.endswith('/comparisons/{comparison_id}'):
                _add_boundary_examples(media, examples['scenarios'])
        for parameter in target.get('parameters', []):
            parameter['example'] = entry['parameters'][parameter['name']]
    expected_records = {'MethodologyV3CatalogueRecord': catalogue['catalogue'],
                        'MethodologyV3ProfileSetRecord': catalogue['profile_set']}
    for model, value in expected_records.items():
        matches = [item['value'] for item in examples['records'] if item['model'] == model]
        if matches != [value]:
            raise ValueError(f'Example diverges from canonical source: {model}')
    design['info'].update(fragment['info'])
    design['info']['description'] += '\n\nRuntime interface: ' + runtime['info'].get('description', '')
    design['info']['x-runtime-version'] = runtime['info']['version']
    tags = design.setdefault('tags', [])
    if {t['name'] for t in tags} & {t['name'] for t in fragment['tags']}:
        raise ValueError('Design tag collision')
    tags.extend(fragment['tags'])
    design['x-methodology'] = {**fragment['x-methodology'],
        'catalogue_version': catalogue['catalogue']['catalogue_version'],
        'profile_set_version': catalogue['profile_set']['profile_set_version'],
        'example_notice': examples['notice']}
    design['x-methodology-source-index'] = sources
    _check_references(design)
    return design
