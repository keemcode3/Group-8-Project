document.addEventListener("DOMContentLoaded", function () {
    const searchInput = document.getElementById("menuSearch");

    const filterButtons =
        document.querySelectorAll(".filter-button");

    const menuCards =
        document.querySelectorAll(".menu-card");

    const menuResults =
        document.getElementById("menuResults");

    const noMenuResults =
        document.getElementById("noMenuResults");

    const clearFilters =
        document.getElementById("clearFilters");


    // Prevent errors on other webpages

    if (!searchInput || !menuResults || !noMenuResults) {
        return;
    }


    let selectedCategory = "All";


    // Filter menu items

    function filterMenu() {
        const searchText =
            searchInput.value.toLowerCase().trim();

        let visibleItems = 0;


        menuCards.forEach(function (card) {
            const name =
                card.dataset.name.toLowerCase();

            const description =
                card.dataset.description.toLowerCase();

            const category = card.dataset.category;


            const matchesCategory =
                selectedCategory === "All" ||
                category === selectedCategory;


            const matchesSearch =
                name.includes(searchText) ||
                description.includes(searchText);


            if (matchesCategory && matchesSearch) {
                card.hidden = false;

                visibleItems++;
            }
            else {
                card.hidden = true;
            }
        });


        // Update the number of visible items

        menuResults.textContent =
            visibleItems + " menu items found";


        // Display an error message if nothing matches

        noMenuResults.hidden = visibleItems !== 0;
    }


    // Search bar event

    searchInput.addEventListener("input", function () {
        filterMenu();
    });


    // Update selected category

    filterButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            selectedCategory = button.dataset.category;


            filterButtons.forEach(function (btn) {
                btn.classList.remove("active");

                btn.setAttribute("aria-pressed", "false");
            });


            button.classList.add("active");

            button.setAttribute("aria-pressed", "true");


            filterMenu();
        });
    });


    // Reset search and category filters

    if (clearFilters) {
        clearFilters.addEventListener("click", function () {
            searchInput.value = "";

            selectedCategory = "All";


            filterButtons.forEach(function (button) {
                const isAll =
                    button.dataset.category === "All";

                button.classList.toggle("active", isAll);

                button.setAttribute("aria-pressed", isAll);
            });


            filterMenu();
        });
    }


    // Initialize the menu

    filterMenu();
});