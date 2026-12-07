using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Linq;

namespace RetroBites.Models
{
    public class Order
    {
        public int OrderID { get; set; }

        [Required(ErrorMessage = "Customer name is required.")]
        [StringLength(100)]
        public string CustomerName { get; set; } = "";

        public DateTime OrderDate { get; set; } = DateTime.UtcNow;

        public List<OrderItem> OrderItems { get; set; }
            = new List<OrderItem>();

        [Required(ErrorMessage = "Please select a fulfillment method.")]
        public string FulfillmentMethod { get; set; } = "";

        public string OrderStatus { get; set; } = "Draft";

        [Range(typeof(decimal), "0.00", "1.00")]
        public decimal TaxRate { get; set; } = 0.06m;

        public int TotalItems
        {
            get
            {
                return OrderItems.Sum(item => item.Quantity);
            }
        }

        public decimal Subtotal
        {
            get
            {
                return OrderItems.Sum(item => item.Subtotal);
            }
        }

        public decimal TaxAmount
        {
            get
            {
                return Math.Round(Subtotal * TaxRate, 2,
                    MidpointRounding.AwayFromZero);
            }
        }

        public decimal Total
        {
            get
            {
                return Subtotal + TaxAmount;
            }
        }
    }
}