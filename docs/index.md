# upcheck

**Will your dependencies install on that Python?**

```console
$ upcheck . --python 3.15 --platform windows-arm64
```

It reads your requirements, queries PyPI, and lists the packages with no
compatible wheel for the target Python, ABI and platform.

## Install

```console
pip install upcheck
```

## Quick start

```console
$ upcheck
target    Python 3.15 (GIL) on windows-arm64
packages  2

OK (2)
  packaging                  26.4         wheel available
  mypy                       2.4.1        wheel available

result    2 ok, 0 warnings, 0 blockers
```

See the [API reference](api.md) for the library interface.
