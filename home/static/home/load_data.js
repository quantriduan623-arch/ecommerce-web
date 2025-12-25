$(document).ready(function () {

    /* ==============================
       FUNCTION LOAD PAGE (CORE)
    ============================== */
    function loadPage(pageNumber, url, requestData) {
        requestData = requestData || {};
        requestData.page = pageNumber;

        $.ajax({
            url: `/${url}/?page=${pageNumber}`,
            method: 'GET',
            data: requestData,
            success: function (data) {
                var items = data.items;
                var hasNext = data.has_next;
                var hasPrevious = data.has_previous;
                var currentPage = data.page_number;

                $(".row.grid").empty();

                for (var key in items) {
                    var temp = `
                        <div class="col-sm-6 col-lg-4 all ${items[key].category}">
                            <input class="item-slug" value="${items[key].slug}" type="hidden">
                            <input class="item-quantity" value="1" type="hidden">
                            <div class="box">
                                ${items[key].discount ? `<div class="label"><p>${items[key].discount}% OFF</p></div>` : ''}
                                <div>
                                    <div class="img-box">
                                        <a href="${items[key].get_absolute_url}">
                                            <img src="${items[key].image}" alt="">
                                        </a>
                                    </div>
                                    <div class="detail-box">
                                        <h5>${items[key].title}</h5>
                                        <p>${items[key].description}</p>
                                        <div class="options">
                                            <h6>
                                                ${items[key].discount
                                                    ? `<s>${items[key].price}đ</s> ${items[key].get_final_price}đ`
                                                    : `${items[key].get_final_price}đ`}
                                            </h6>
                                            <a href="" class="add-to-cart">
                                                <svg version="1.1" xmlns="http://www.w3.org/2000/svg"
                                                     viewBox="0 0 456.029 456.029">
                                                    <path d="M345.6,338.862c-29.184,0-53.248,23.552-53.248,53.248
                                                    c0,29.184,23.552,53.248,53.248,53.248
                                                    c29.184,0,53.248-23.552,53.248-53.248
                                                    C398.336,362.926,374.784,338.862,345.6,338.862z"/>
                                                </svg>
                                            </a>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    `;
                    $(".row.grid").append(temp);
                }

                /* ==============================
                   PAGINATION
                ============================== */
                $('.page-item').empty();

                if (hasPrevious) {
                    $('#first-page-div').append(
                        `<button class="page-link" id="first-page-button">&laquo;</button>`
                    );
                    $('#previous-div').append(
                        `<button class="page-link" id="prev-button">&#8249;</button>`
                    );
                }

                $('#current-page').html(currentPage);

                if (hasNext) {
                    $('#next-div').append(
                        `<button class="page-link" id="next-button">&#8250;</button>`
                    );
                    $('#last-page-div').append(
                        `<button class="page-link" id="last-page-button">&raquo;</button>`
                    );
                }

                $('#prev-button').on('click', function () {
                    if (currentPage > 1) {
                        loadPage(currentPage - 1, url, requestData);
                    }
                });

                $('#next-button').on('click', function () {
                    if (hasNext) {
                        loadPage(currentPage + 1, url, requestData);
                    }
                });

                $('#first-page-button').on('click', function () {
                    loadPage(1, url, requestData);
                });

                $('#last-page-button').on('click', function () {
                    loadPage(data.num_pages, url, requestData);
                });
            },
            error: function (error) {
                console.log(error);
            }
        });
    }

    /* ==============================
       SEARCH
    ============================== */
    $("#search-form").submit(function (event) {
        event.preventDefault();

        var query = $('#search-input').val();
        $(".select-category-btn").removeClass("active");
        $("#all-categories").addClass("active");

        loadPage(1, 'search-item', { query: query });
    });

    /* ==============================
       CATEGORY FILTER (FIX ALL)
    ============================== */
    $(".select-category-btn").click(function () {
        $(".select-category-btn").removeClass("active");
        $(this).addClass("active");
        $("#search-input").val('');

        var category = this.dataset.filter;

        if (category === "All") {
            loadPage(1, 'load-items-data-view', null);
        } else {
            loadPage(1, 'categories', { category: category });
        }
    });

    /* ==============================
       INIT LOAD (VERY IMPORTANT)
    ============================== */// INIT: load ALL products when entering Menu
$(".select-category-btn").removeClass("active");
$("#all-categories").addClass("active");
loadPage(1, 'load-items-data-view', null);


});

