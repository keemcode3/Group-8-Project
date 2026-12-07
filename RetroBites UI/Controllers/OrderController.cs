using Microsoft.AspNetCore.Mvc;

namespace RetroBites.Controllers
{
    public class OrderController : Controller
    {
        // Displays the customer's current order
        public IActionResult Index()
        {
            return View();
        }

        // Adds a menu item to the order
        [HttpPost]
        public IActionResult AddItem(int itemId)
        {
            // TODO: Implement adding an item

            return RedirectToAction(nameof(Index));
        }

        // Removes a menu item from the order
        [HttpPost]
        public IActionResult RemoveItem(int itemId)
        {
            // TODO: Implement removing an item

            return RedirectToAction(nameof(Index));
        }

        // Modifies the quantity of an item
        [HttpPost]
        public IActionResult ModifyOrder(int itemId, int quantity)
        {
            // TODO: Implement quantity modification

            return RedirectToAction(nameof(Index));
        }

        // Displays the checkout page
        public IActionResult Checkout()
        {
            return View();
        }

        // Selects the customer's fulfillment method
        [HttpPost]
        public IActionResult SelectFulfillmentMethod(string method)
        {
            // TODO: Store the fulfillment method

            return RedirectToAction(nameof(Checkout));
        }

        // Submits the customer's order
        [HttpPost]
        public IActionResult SubmitOrder()
        {
            // TODO: Validate and submit the order

            return StatusCode(501);
        }

        // Displays the order confirmation page
        public IActionResult Confirmation()
        {
            return View();
        }
    }
}