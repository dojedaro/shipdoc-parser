# Export every doc.docx under a folder to doc.pdf with Microsoft Word, in a separate Word instance.
param([Parameter(Mandatory)][string]$Folder)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
    Get-ChildItem $Folder -Recurse -Filter doc.docx | ForEach-Object {
        $d = $word.Documents.Open($_.FullName, $false, $true)
        $d.ExportAsFixedFormat(($_.FullName -replace '\.docx$', '.pdf'), 17)
        $d.Close([ref]0)
    }
} finally { $word.Quit([ref]0) }
