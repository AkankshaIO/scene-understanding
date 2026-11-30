from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    id: str
    title: str
    blurb: str
    filename: str
    credit: str


SAMPLES: tuple[Sample, ...] = (
    Sample(
        id="warehouse",
        title="Warehouse floor",
        blurb="A crew walks past a forklift.",
        filename="warehouse.mp4",
        credit="Mixkit — Business people walking in the warehouse",
    ),
    Sample(
        id="shop",
        title="Supermarket aisle",
        blurb="Two shoppers check a product, then the shelf.",
        filename="shop.mp4",
        credit="Mixkit — Browsing items in a supermarket",
    ),
    Sample(
        id="street",
        title="Shopping street",
        blurb="People walk a busy street at normal speed.",
        filename="street.mp4",
        credit="Mixkit — People walking in the street in Japan",
    ),
)

BY_ID = {sample.id: sample for sample in SAMPLES}
