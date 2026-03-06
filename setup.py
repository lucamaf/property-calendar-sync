from setuptools import setup, find_packages

setup(
    name="property-calendar-sync",
    version="1.0.0",
    description="Sync property events from Unikvacation to Google Calendar",
    author="Property Calendar Sync",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.9",
    install_requires=[
        "selenium>=4.18.1",
        "webdriver-manager>=4.0.1",
        "google-auth>=2.28.2",
        "google-auth-oauthlib>=1.2.0",
        "google-auth-httplib2>=0.2.0",
        "google-api-python-client>=2.121.0",
        "apscheduler>=3.10.4",
        "python-dotenv>=1.0.1",
        "requests>=2.31.0",
        "click>=8.1.7",
        "colorlog>=6.8.2",
    ],
    extras_require={
        "dev": [
            "pytest>=8.1.1",
            "pytest-mock>=3.14.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "property-calendar-sync=main:cli",
        ],
    },
)
