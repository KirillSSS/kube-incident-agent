"""Compare the production wire/envelope/binding boundary with journal predicates."""
from collections import Counter
import itertools
import sys

from foundation_trace import (ALTERNATIVE, PRIMARY, same_query, tool_binding_failure, validate_tool_arguments,
                              validate_tool_identity)
from verify_first_investigation import parse_json, require


def classify(case, views, cursors, observations, registered):
    tools = case['parsed']
    if tools is None:
        # The independent checker consumes typed journal objects. Incomplete wire
        # requests must be unusable as a typed witness, without replaying parsing.
        try:
            for tool in case['submitted']:
                validate_tool_arguments(tool)
        except ValueError:
            return 'parse', 'DecisionSchemaMismatch', None
        raise ValueError('malformed wire decision accepted as a typed witness')
    try:
        for tool in tools:
            validate_tool_arguments(tool)
    except ValueError:
        return 'envelope', 'ToolArguments', None
    try:
        for tool in tools:
            validate_tool_identity(tool, views)
    except ValueError as error:
        if str(error).lower() == 'pod workload mismatch':
            return 'envelope', 'PodWorkloadMismatch', 'Use the container or probe target matching the observed Pod.'
        return 'envelope', 'UnseenPodIdentity', None
    for tool in tools:
        failure = tool_binding_failure(tool, cursors, observations, registered)
        if failure is not None:
            return 'binding', 'SessionBinding', failure
    return 'accepted', None, None


def compare(lines):
    expected = set(itertools.product((PRIMARY, ALTERNATIVE), ('B1', 'C1')))
    counts = Counter()
    for line in lines:
        fixture = parse_json(line)
        model, treatment, views, registered = (fixture[k] for k in ('model', 'treatment', 'views', 'registered'))
        expected.remove((model, treatment))
        cursors = {k: same_query(tool) for k, tool in fixture['cursors'].items()}
        observations = {v['evidenceId']: (None, v['rows']) for v in views}
        cases = fixture['cases']
        require(len(cases) == len({case['name'] for case in cases}) == 47, 'missing or duplicated boundary case')
        for case in cases:
            result = classify(case, views, cursors, observations, registered)
            actual = tuple(case[k] for k in ('stage', 'reason', 'rule'))
            compare_rule = result[1] not in ('DecisionSchemaMismatch', 'UnseenPodIdentity')
            require(result[:2] == actual[:2] and (not compare_rule or result[2] == actual[2]),
                    f"{model} {treatment} {case['name']}: checker {result}, runtime {actual}")
            counts[result[0]] += 1
        print(f'{model} {treatment}: {len(cases)} cases matched.')
    require(not expected, 'missing profile or treatment')
    print(f'Matched {sum(counts.values())} boundary cases; {dict(counts)}.')


if __name__ == '__main__':
    compare(sys.stdin)
