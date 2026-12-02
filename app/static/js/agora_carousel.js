const carousel = document.querySelector("[data-agora-carousel]");
if (carousel) {
    const cards = [...carousel.querySelectorAll("[data-agora-item]")];
    const controls = carousel.querySelector("[data-agora-controls]");
    const position = controls.querySelector("[data-agora-position]");
    const buttons = [...controls.querySelectorAll("button")];
    let current = Math.max(0, cards.findIndex(card => card.dataset.agoraItem === carousel.dataset.featured));

    function show(index) {
        current = (index + cards.length) % cards.length;
        cards.forEach((card, cardIndex) => { card.hidden = cardIndex !== current; });
        position.textContent = `${current + 1} of ${cards.length}`;
    }

    show(current);
    if (cards.length > 1) {
        controls.hidden = false;
        buttons.forEach(button => button.addEventListener("click", () => show(current + Number(button.dataset.agoraStep))));
        controls.addEventListener("keydown", event => {
            if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
            event.preventDefault();
            show(current + (event.key === "ArrowLeft" ? -1 : 1));
        });
    }
}
