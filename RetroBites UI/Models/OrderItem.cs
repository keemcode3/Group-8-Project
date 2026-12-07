using System.ComponentModel.DataAnnotations;

namespace RetroBites.Models
{
    public class OrderItem
    {
        public int OrderItemID { get; set; }

        public int OrderID { get; set; }

        public int MenuItemID { get; set; }

        public MenuItem? MenuItem { get; set; }

        [Range(1, 99, ErrorMessage = "Quantity must be between 1 and 99.")]
        public int Quantity { get; set; } = 1;

        [Range(typeof(decimal), "0.01", "999.99",
            ErrorMessage = "Invalid item price.")]
        public decimal UnitPrice { get; set; }

        [StringLength(500)]
        public string Customizations { get; set; } = "";

        [Range(typeof(decimal), "0.00", "999.99",
            ErrorMessage = "Invalid customization price.")]
        public decimal CustomizationPrice { get; set; } = 0.00m;

        [StringLength(250, ErrorMessage =
            "Special instructions cannot exceed 250 characters.")]
        public string SpecialInstructions { get; set; } = "";

        public decimal Subtotal
        {
            get
            {
                return (UnitPrice + CustomizationPrice) * Quantity;
            }
        }
    }
}