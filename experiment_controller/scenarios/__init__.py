from . import s01, s02, s03, s04, s05, s08, s09


def register(modules):
    result = {}
    for module in modules:
        meta = module.META
        if (meta.keys() != s01.META.keys() or not all(meta.values()) or meta['id'] in result
                or 'fault' not in module.REQUIRED_EVIDENCE
                or any(not key.isidentifier() or key in ('baseline', 'recovery')
                       or not callable(check) for key, check in module.REQUIRED_EVIDENCE.items())
                or not all(callable(getattr(module, name, None))
                           for name in ('prepare', 'inject', 'predicates', 'reset', 'validate_plan'))):
            raise ValueError('Invalid scenario registration')
        result[meta['id']] = module
    return result


REGISTRY = register([s01, s02, s03, s04, s05, s08, s09])
