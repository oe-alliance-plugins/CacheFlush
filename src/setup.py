from re import search
from setuptools import setup
import setup_translate

pkg = 'Extensions.CacheFlush'
with open('CacheFlush/__init__.py', encoding='utf-8') as f:
    version = search(r'__version__ = "([^"]+)"', f.read()).group(1)  # The version is only kept there.

setup(name='enigma2-plugin-extensions-cacheflush',
       version=version,
       description="Clears the Linux memory cache automatically or on demand",
       package_dir={pkg: 'CacheFlush'},
       packages=[pkg],
       package_data={pkg: ['*.png', '*.xml', 'locale/*/LC_MESSAGES/*.mo']},
       cmdclass=setup_translate.cmdclass,  # for translation
      )
