from dataclasses import dataclass


@dataclass(frozen=True)
class PhilosophicalQuote:
    quote_id: str
    philosopher_name: str
    quote_text: str
    source_work: str
    source_reference: str
    translator: str
    source_url: str
    portrait_path: str
    image_attribution: str
    image_url: str
    image_license: str
    image_license_url: str
    is_active: bool = True
    theme: str = "wisdom"
