using Microsoft.AspNetCore.Mvc;
using RetroBites.Models;
using System.Collections.Generic;
using System.Linq;
using RetroBites.Data;

namespace RetroBites.Controllers
{
    public class MenuController : Controller
    {
        // Retrieves menu items from our shared data source
        private static readonly IReadOnlyList<MenuItem> menuItems
            = MenuData.Items;

        // Displays the entire menu
        [HttpGet]
        public IActionResult Index()
        {
            return View(menuItems.ToList());
        }

        // Displays lunch items
        [HttpGet]
        public IActionResult Lunch()
        {
            return View(menuItems.Where(item => item.Category == "Lunch").ToList());
        }

        // Displays dessert items
        [HttpGet]
        public IActionResult Desserts()
        {
            return View(menuItems.Where(item => item.Category == "Desserts").ToList());
        }

        // Displays drink items
        [HttpGet]
        public IActionResult Drinks()
        {
            return View(menuItems.Where(item => item.Category == "Drinks").ToList());
        }

        // Displays details of a specific menu item
        [HttpGet]
        public IActionResult ViewMenuItem(int itemId)
        {
            if (itemId <= 0)
            {
                return BadRequest("Invalid menu item ID.");
            }

            MenuItem? item = menuItems.FirstOrDefault(
                item => item.ItemID == itemId);

            if (item == null)
            {
                return NotFound("Menu item could not be found.");
            }

            return View(item);
        }
    }
}
