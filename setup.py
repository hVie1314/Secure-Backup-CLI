#!/usr/bin/env python3
"""
Script setup cho backup-cli.

Cài đặt với:
    pip install -e .

Sau đó chạy với:
    backup-cli <command> [args]
"""

from setuptools import setup, find_packages

setup(
    name='backup-cli',
    version='1.0.0',
    description='Secure backup and restore CLI with integrity verification',
    author='hVie1314',
    packages=find_packages(),
    python_requires='>=3.11',
    entry_points={
        'console_scripts': [
            'backup-cli=backup_cli.cli:main',
        ],
    },
    extras_require={
        'yaml': ['PyYAML>=6.0'],
    },
    classifiers=[
        'Development Status :: 4 - Beta',
        'Intended Audience :: Developers',
        'Topic :: System :: Archiving :: Backup',
        'Programming Language :: Python :: 3.11',
    ],
)
