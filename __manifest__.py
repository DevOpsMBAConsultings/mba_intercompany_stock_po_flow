{
    'name': 'MBA Inter-Company Stock & PO Flow',
    'version': '19.0.1.0.2',
    'category': 'Inventory/Purchase',
    'summary': 'Configurable inter-company Purchase to Sale Order and Stock delivery automation',
    'description': (
        'Automatically creates (and optionally confirms) a Sale Order in the '
        'supplying company when a Purchase Order targeting that company is confirmed. '
        'Can be enabled or disabled per company in Settings.'
    ),
    'author': 'MBA Consultings, Brooks Gonzalez',
    'website': 'https://www.mbaconsultings.com',
    'depends': ['sale_stock', 'purchase_stock'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/purchase_order_views.xml',
        'views/sale_order_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
