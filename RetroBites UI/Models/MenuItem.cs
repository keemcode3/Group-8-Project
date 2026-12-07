using System.ComponentModel.DataAnnotations;

namespace RetroBites.Models
{
    public class MenuItem
    {
        public int ItemID { get; set; }

        [Required(ErrorMessage = "Menu item name is required.")]
        [StringLength(100)]
        public string Name { get; set; } = "";

        [Required(ErrorMessage = "Description is required.")]
        [StringLength(500)]
        public string Description { get; set; } = "";

        [Range(typeof(decimal), "0.01", "999.99",
            ErrorMessage = "Price must be between $0.01 and $999.99.")]
        public decimal Price { get; set; }

        [Required(ErrorMessage = "Category is required.")]
        public string Category { get; set; } = "";

        public string ImageUrl { get; set; } = "";

        public bool IsAvailable { get; set; } = true;

        public bool IsCustomizable { get; set; } = false;
    }
}