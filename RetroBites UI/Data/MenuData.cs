using RetroBites.Models;
using System.Collections.Generic;

namespace RetroBites.Data
{
    public static class MenuData
    {
        public static IReadOnlyList<MenuItem> Items { get; }
            = new List<MenuItem>()
        {
            new MenuItem
            {
                ItemID = 1,
                Name = "Classic cheeseburger",
                Description = "Griddled beef, American cheese, pickles and house sauce.",
                Price = 10.50m,
                Category = "Lunch",
                ImageUrl = "/images/cheeseburger.jpg",
                IsAvailable = true,
                IsCustomizable = true
            },

            new MenuItem
            {
                ItemID = 2,
                Name = "Double bacon burger",
                Description = "Two beef patties, crispy bacon, American cheese and house sauce.",
                Price = 11.00m,
                Category = "Lunch",
                ImageUrl = "/images/baconburger.jpg",
                IsAvailable = true,
                IsCustomizable = true
            },

            new MenuItem
            {
                ItemID = 3,
                Name = "Warm apple pie",
                Description = "Cinnamon-spiced apples served with vanilla ice cream.",
                Price = 6.50m,
                Category = "Desserts",
                ImageUrl = "/images/applepie.jpg",
                IsAvailable = true,
                IsCustomizable = false
            },

            new MenuItem
            {
                ItemID = 4,
                Name = "House iced tea",
                Description = "Bold black tea, brewed in-house and poured over ice.",
                Price = 3.50m,
                Category = "Drinks",
                ImageUrl = "/images/icedtea.jpg",
                IsAvailable = true,
                IsCustomizable = false
            }
        }.AsReadOnly();
    }
}