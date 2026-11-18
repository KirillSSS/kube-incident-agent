from . import s01


def register(modules):
    result = {}
    for module in modules:
        meta = module.META
        if (meta.keys() != s01.META.keys() or not all(meta.values()) or meta['id'] in result
                or not all(callable(getattr(module, name, None))
                           for name in ('prepare', 'inject', 'predicates', 'reset'))):
            raise ValueError('Invalid scenario registration')
        result[meta['id']] = module
    return result


REGISTRY = register([s01])
