import boto3

# Initialize S3 client/resource
s3 = boto3.resource('s3')
bucket_name = 'maintwizai'
prefix_master = 'apollo/'

# # prefix = 'processed_pdfs/22d-um001_-en-e.pdf'
# selected_files = [
#     # f"{prefix}processed_pdfs/iRAM Manual HF.pdf"
#     # f"{prefix}text_and_image_chunks/iRAM Manual HF.pdf",
#     # f"{prefix}pdf_manuals/iRAM Manual HF.pdf",
#     # f"apollo/processed_pdfs/Adjustable Frequency AC Drive.pdf",
#     f"apollo/processed_pdfs/CBU Mixing HF 440 HPP.pdf",
#     # f"apollo/processed_pdfs/Comprehensive DevOps Services Across Major Cloud Platforms-2.pdf",
# ]

selected_files = [
    "apollo/processed_pdfs/CBU Mixing HF 440 HPP.pdf",
    "apollo/processed_pdfs/CHP-K203.pdf",
    "apollo/processed_pdfs/Chiller manual.pdf",
    "apollo/processed_pdfs/DPT  FL-K717.pdf",
    "apollo/processed_pdfs/F440 P3 Hyd Circuits.pdf",
    "apollo/processed_pdfs/F440 P3 Ram Unit Hyd Circuits.pdf",
    "apollo/processed_pdfs/Mix Manual 11 12 14.pdf",
    "apollo/processed_pdfs/POC for Apollo Requirements I+T.pdf",
    "apollo/processed_pdfs/RAM Control Block Documentation.pdf",
    "apollo/processed_pdfs/RAM Detail Circuit.pdf",
    "apollo/processed_pdfs/Storage Tank s-68 ST-K60690.pdf",
    "apollo/processed_pdfs/Troubleshooting Guidelines.pdf",
    "apollo/processed_pdfs/iRAM Manual HF.pdf",
]


for prefix in selected_files:
    print("prefix",prefix)
    # prefix = 'pdf_manuals/'
    # thermax-boiler-operation.pdf
    # pump_troubleshooting_table.pdf'  

    bucket = s3.Bucket(bucket_name)

    # Step 1: List all files
    files = list(bucket.objects.filter(Prefix=prefix))

    if not files:
        print("No files found.")
    else:
        print("Files to be deleted:")
        for obj in files:
            print(f"- {obj.key}")
        
        for obj in files:
                obj.delete()
                print(f"Deleted: {obj.key}")
        print("\nAll listed files deleted.")

        
        # # Step 2: Confirm deletion
        # confirm = input("\nDo you want to delete these files? (yes/no): ").strip().lower()
        # if confirm == 'yes':
        #     for obj in files:
        #         obj.delete()
        #         print(f"Deleted: {obj.key}")
        #     print("\nAll listed files deleted.")
        # else:
        #     print("Deletion aborted.")
